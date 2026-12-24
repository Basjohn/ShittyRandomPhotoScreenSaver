"""Centralized media controller for system/Spotify playback.

Provides a thin abstraction over Windows 10/11 Global System Media
Transport Controls (GSMTC) when available, with a safe no-op fallback
when APIs or dependencies are missing.

The controller exposes polling reads, while the Media runtime owner determines
cadence and submits potentially blocking reads through ThreadManager.

On Windows, GSMTC/WinRT calls are treated as potentially blocking IO
and are executed via ThreadManager with a hard timeout so they cannot
stall the UI thread or test runner. All failures are soft, reported through the
asynchronous command-result contract, and never raise into the caller.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, Callable, Iterable, Optional
import threading

from core.logging.logger import get_logger, is_verbose_logging
from core.media.provider_registry import (
    normalize_provider_id,
    provider_matches_source_app_user_model_id,
)

logger = get_logger(__name__)


class MediaPlaybackState(Enum):
    """Normalized playback state used by the UI.

    Values are deliberately coarse so we can map different platform
    enums into a consistent set.
    """

    UNKNOWN = "unknown"
    STOPPED = "stopped"
    PAUSED = "paused"
    PLAYING = "playing"


@dataclass
class MediaTrackInfo:
    """Snapshot of the current media track/state."""

    title: str = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    state: MediaPlaybackState = MediaPlaybackState.UNKNOWN
    can_play_pause: bool = False
    # Preserve the provider's exact GSMTC transport capabilities so the
    # controller can choose a state-specific Play/Pause request when offered,
    # while the presentation consumes only the aggregate fact above.
    can_play: bool = False
    can_pause: bool = False
    can_toggle_play_pause: bool = False
    can_next: bool = False
    can_previous: bool = False
    can_seek: bool = False
    # Optional album artwork bytes (e.g. PNG/JPEG), if available.
    artwork: Optional[bytes] = None
    # Runtime-only identity of the selected GSMTC host. Never persisted.
    source_app_user_model_id: str = ""
    # Runtime-only timeline snapshot captured by the existing GSMTC query.
    # These fields never introduce their own timer or polling cadence.
    position_ms: Optional[int] = None
    duration_ms: Optional[int] = None


def media_track_identity(info: MediaTrackInfo) -> tuple[str, str, str, str, str]:
    """Exact host + track metadata that an artwork payload belongs to.

    A timeline-only GSMTC edge cannot change artwork by itself. When a fresh
    query returns this same identity, the already-held artwork payload is reused
    instead of re-reading the WinRT thumbnail stream. Artwork changes on the
    same track arrive as a media-properties edge, which always reads.
    """

    return (
        info.source_app_user_model_id,
        info.title,
        info.artist,
        info.album,
        info.album_artist,
    )


@dataclass(frozen=True)
class MediaCommandResult:
    """Completed provider result for one asynchronously submitted command."""

    action: str
    operation: str
    succeeded: bool
    provider_result: bool | None
    error: str = ""


class BaseMediaController:
    """Abstract media controller interface.

    Implementations must be safe to call from the UI thread. All
    methods should catch and log their own failures rather than raising.
    """

    def __init__(self, thread_manager=None) -> None:
        self._thread_manager = thread_manager
        self._runtime_generation = None
        self._retired = False
        self._task_owner_id = f"{id(self):x}"
        self._command_result_handler: Callable[[MediaCommandResult], None] | None = None
        self._work_executor: Callable[[Callable[[], None]], bool] | None = None

    def set_thread_manager(self, thread_manager) -> None:
        """Inject the engine-owned ThreadManager."""
        self._thread_manager = thread_manager

    def set_runtime_generation(self, runtime_generation) -> None:
        """Tag controller work for the owning screensaver runtime generation."""
        self._runtime_generation = runtime_generation

    def set_command_result_handler(
        self,
        handler: Callable[[MediaCommandResult], None] | None,
    ) -> None:
        """Install the neutral runtime owner's asynchronous completion sink."""

        self._command_result_handler = handler

    def set_work_executor(
        self,
        executor: Callable[[Callable[[], None]], bool] | None,
    ) -> None:
        """Install the owner's Media-only serial lane for transport commands.

        PW-02: the shared runtime owner injects this so a command never queues
        behind network work in the FIFO IO pool. Controllers used without an
        owner (tools/tests) keep the IO submission.
        """

        self._work_executor = executor

    def retire(self) -> None:
        """Close new command/query admission; in-flight WinRT work may finish fenced."""
        try:
            self.stop_event_observation()
        except Exception:
            logger.debug("[MEDIA_EVENT] stop_event_observation during retire failed", exc_info=True)
        self._retired = True
        self._thread_manager = None
        self._command_result_handler = None
        self._work_executor = None

    def close_work_context(self) -> bool:
        """Release any retained transport/query context on its owner thread.

        Controllers without a thread-affine transport context have nothing to
        release. Windows GSMTC overrides this for its retained asyncio/WinRT
        query context.
        """

        return True

    # ------------------------------------------------------------------
    # Event observation contract (presentation-neutral).
    #
    # An implementation that can observe native dirty edges overrides these. The
    # owner (``_SharedMediaRuntimeOwner``) supplies ``on_dirty(reason)`` (invoked
    # from a native/background thread — it may ONLY capture a tiny reason and hand
    # a dirty edge back through the owner's threading infra; it must not query,
    # await, decode, or touch presentation) and an optional ``on_established(ok,
    # detail)`` completion. No query/read path lives here: the existing
    # command/query APIs remain the only provider mutation/read path.
    # ------------------------------------------------------------------
    def supports_event_observation(self) -> bool:
        """Whether this controller can observe native dirty edges."""

        return False

    def start_event_observation(
        self,
        on_dirty: Callable[[str], None],
        on_established: Callable[[bool, str], None] | None = None,
    ) -> bool:
        """Begin native dirty-edge observation. Default: unsupported (no-op)."""

        del on_dirty, on_established
        return False

    def stop_event_observation(self) -> None:
        """Deterministically detach all native subscriptions. Default: no-op."""

        return None

    def is_event_observation_active(self) -> bool:
        """Whether native observation is currently established."""

        return False

    def get_current_track(self) -> Optional[MediaTrackInfo]:  # pragma: no cover - interface
        """Return a snapshot of the current track or None if unavailable."""

        raise NotImplementedError

    # Control methods return queue admission immediately. The asynchronous
    # MediaCommandResult reports the provider's actual completion separately.
    def play_pause(
        self,
        desired_state: MediaPlaybackState | None = None,
    ) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def next(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def previous(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def seek_fraction(self, fraction: float) -> bool:  # pragma: no cover - interface
        raise NotImplementedError


class NoOpMediaController(BaseMediaController):
    """Fallback controller used when no platform integration is available."""

    def get_current_track(self) -> Optional[MediaTrackInfo]:
        return None

    def play_pause(
        self,
        desired_state: MediaPlaybackState | None = None,
    ) -> bool:
        del desired_state
        # Intentionally a no-op
        logger.debug("[MEDIA] play_pause called on NoOpMediaController")
        return False

    def next(self) -> bool:
        logger.debug("[MEDIA] next called on NoOpMediaController")
        return False

    def previous(self) -> bool:
        logger.debug("[MEDIA] previous called on NoOpMediaController")
        return False

    def seek_fraction(self, fraction: float) -> bool:
        logger.debug(
            "[MEDIA] seek_fraction(%s) called on NoOpMediaController", fraction
        )
        return False


class WindowsGlobalMediaController(BaseMediaController):
    """Windows 10/11 GSMTC-based controller.

    Uses winrt.windows.media.control if available.

    Implementation note: WinRT awaits may stall and do not always honor
    cancellation. To keep UI polling safe, async calls are executed on
    the ThreadManager IO pool with a hard timeout.
    
    Timeout resilience: When GSMTC times out (common when media is paused),
    returns the last known valid info instead of None to prevent spurious
    widget hiding.
    """

    def __init__(self, thread_manager=None, app_filter: str = "spotify") -> None:
        super().__init__(thread_manager)
        self._provider_id: Optional[str] = normalize_provider_id(app_filter)
        # Retain this attribute for diagnostic compatibility.  It is no longer
        # used as a substring filter.
        self._app_filter: str = self._provider_id or str(app_filter or "").strip().lower()
        self._available: bool = False
        self._MediaManager = None
        self._PlaybackStatus = None
        self._gsmc_inflight = False
        # Transport commands (play/pause/next/previous) are fire-and-forget and
        # must never block the GUI caller, so they get their own inflight guard
        # rather than sharing the query guard: a background status query must not
        # be able to drop a user's transport command, and vice versa.
        self._command_inflight = False
        # Cache last valid info for timeout resilience
        self._last_valid_info: Optional[MediaTrackInfo] = None
        self._last_valid_info_ts: float = 0.0
        self._timeout_cache_ttl: float = 30.0  # Use cached info for up to 30s on timeout
        # Native GSMTC event observation. The manager and observed session must be
        # RETAINED for their subscriptions to remain live, so they are owned here
        # (not requested per-query as the poll path does). Tokens are detached
        # deterministically on stop/retire; a generation integer fences any native
        # callback that a swap/teardown has already superseded.
        self._observation_lock = threading.RLock()
        self._event_on_dirty: Callable[[str], None] | None = None
        self._event_on_established: Callable[[bool, str], None] | None = None
        self._event_manager = None
        self._event_session = None
        self._manager_tokens: list[tuple[Callable[[Any], None], Any]] = []
        self._session_tokens: list[tuple[Callable[[Any], None], Any]] = []
        self._observation_generation = 0
        self._observation_active = False
        # Retained GSMTC manager/session wrappers are thread-affine.  Their full
        # lifetime (create/subscribe/rebind/unsubscribe/release) therefore lives
        # on one explicit ThreadManager-owned affinity lane, never on the Qt UI
        # thread or an arbitrary IO-pool worker.
        self._observation_lane = None
        # High-frequency GSMTC queries/commands already run on one retained
        # Media affinity lane. Keep their asyncio Proactor loop and manager on
        # that same OS thread instead of creating/destroying both every few
        # seconds. The frozen Diagnostic handle classifier showed Semaphore
        # growth tracking this churn, not image transitions.
        self._work_loop = None
        self._work_loop_thread_id: int | None = None
        self._work_manager = None
        self._init_winrt()

    def _init_winrt(self) -> None:
        try:  # pragma: no cover - exercised indirectly via widget tests
            # Warm up dependent WinRT namespaces so that frozen builds
            # (e.g. Nuitka onefile) include the full dependency tree.
            try:
                import winrt.windows.foundation  # type: ignore[import]  # noqa: F401
            except Exception:
                # Absence of the foundation namespace will be handled by the
                # main import block below, which falls back to a no-op
                # controller when WinRT is not available.
                pass

            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager,
                GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
            )

            self._MediaManager = MediaManager
            self._PlaybackStatus = PlaybackStatus
            self._available = True
            logger.info("[MEDIA] Windows GSMTC controller initialized")
            # H1 diagnostic: record the thread/generation that initializes the
            # GSMTC controller. This is the exact evidence marker that precedes
            # the dual-display replacement-generation native termination.
            try:
                from core.media.media_native_trace import trace_media_native_stage

                trace_media_native_stage(
                    component="media_controller",
                    stage="winrt_init",
                    generation=getattr(self, "_runtime_generation", None),
                    once=False,
                )
            except Exception:
                pass
        except Exception as _:
            logger.info("[MEDIA] Windows media controls not available: %s", _)
            self._available = False

    # ------------------------------------------------------------------
    # Native GSMTC event observation
    #
    # The persistent manager and observed session are RETAINED here so their
    # ``add_*_changed`` subscriptions stay live (the poll path requested a fresh
    # manager per query and discarded it). Native callbacks arrive on a WinRT
    # thread-pool thread; they only capture a coarse reason and hand a dirty edge
    # to the owner's ``on_dirty`` (which performs the UI-thread hop + coalescing).
    # They never query media state, await WinRT, decode artwork, or touch
    # presentation. ``_observation_generation`` fences any callback that a
    # session swap or teardown has already superseded.
    # ------------------------------------------------------------------
    def supports_event_observation(self) -> bool:
        return bool(self._available and not self._retired and self._MediaManager is not None)

    def is_event_observation_active(self) -> bool:
        return bool(self._observation_active and not self._retired)

    def start_event_observation(
        self,
        on_dirty: Callable[[str], None],
        on_established: Callable[[bool, str], None] | None = None,
    ) -> bool:
        if self._retired or not self._available or self._MediaManager is None:
            return False
        tm = self._thread_manager
        if tm is None:
            return False
        with self._observation_lock:
            existing_lane = self._observation_lane
            if existing_lane is not None:
                if self._observation_active and not bool(existing_lane.is_stopped):
                    return True
                # A timed-out/finishing teardown keeps this handle until its owner
                # packet actually releases the retained WinRT state. Never overlap
                # a second manager/session transaction with that pending owner.
                logger.error(
                    "[MEDIA_EVENT] observation owner transaction still exists; "
                    "refusing overlapping retained WinRT ownership"
                )
                return False
            self._event_on_dirty = on_dirty
            self._event_on_established = on_established
            self._observation_generation += 1
            generation = self._observation_generation

        try:
            lane = tm.create_affinity_lane(
                lane_id=f"media_winrt_observe_{self._task_owner_id}_{generation}",
                category="media_event_observation",
                runtime_generation=getattr(self, "_runtime_generation", None),
                owner=self,
            )
        except Exception:
            logger.exception(
                "[MEDIA_EVENT] failed to create retained WinRT affinity lane"
            )
            with self._observation_lock:
                self._event_on_dirty = None
                self._event_on_established = None
            return False

        with self._observation_lock:
            if self._retired or generation != self._observation_generation:
                lane.stop(wait=False)
                return False
            self._observation_lane = lane

        def _establish() -> None:
            self._establish_observation(generation)

        try:
            if not lane.submit(_establish):
                raise RuntimeError("retained WinRT affinity lane rejected setup")
        except Exception:
            logger.exception("[MEDIA_EVENT] failed to submit observation setup")
            with self._observation_lock:
                if self._observation_lane is lane:
                    self._observation_lane = None
                self._event_on_dirty = None
                self._event_on_established = None
            lane.stop(wait=False)
            return False
        return True

    def stop_event_observation(self) -> None:
        """Fence callbacks, then detach/release retained WinRT state on its owner lane."""

        with self._observation_lock:
            # Bump first so in-flight native callbacks become inert before teardown
            # is queued.  Callback functions themselves touch no retained WinRT
            # object after this fence.
            self._observation_generation += 1
            teardown_generation = self._observation_generation
            self._observation_active = False
            self._event_on_dirty = None
            self._event_on_established = None
            lane = self._observation_lane

        if lane is None:
            # No affinity owner means there must not be retained COM/WinRT state.
            # Never "clean up" such state on the caller thread: that is the exact
            # RPC_E_WRONG_THREAD failure this contract prevents.
            with self._observation_lock:
                if (
                    self._event_manager is not None
                    or self._event_session is not None
                    or self._manager_tokens
                    or self._session_tokens
                ):
                    logger.critical(
                        "[MEDIA_EVENT] retained WinRT state exists without its "
                        "affinity lane; refusing wrong-thread release"
                    )
            return

        def _teardown() -> None:
            try:
                self._teardown_observation_on_owner_thread(teardown_generation)
            finally:
                # If the synchronous caller times out, the eventual owner-thread
                # completion still closes new lane admission, releases the logical
                # lane, and only then removes this transaction handle. Until that
                # point start_event_observation() must refuse a second owner.
                lane.stop(wait=False)
                with self._observation_lock:
                    if self._observation_lane is lane:
                        self._observation_lane = None

        try:
            lane.call(_teardown, timeout=2.0)
        except Exception:
            # Keep the lane handle retained.  The queued/active callable retains
            # this controller until it can clear native state on the owner thread;
            # deliberately do not assign the WinRT wrappers to None here.
            logger.exception(
                "[MEDIA_EVENT] retained WinRT teardown did not complete on its "
                "affinity lane"
            )
            return

        if not lane.stop(wait=True, timeout=1.0):
            logger.error(
                "[MEDIA_EVENT] retained WinRT affinity lane did not drain after teardown"
            )
            return
        with self._observation_lock:
            if self._observation_lane is lane:
                self._observation_lane = None

    def _teardown_observation_on_owner_thread(self, generation: int) -> None:
        """Detach subscriptions and release wrappers on the creating OS thread."""

        logger.info(
            "[MEDIA_EVENT][AFFINITY] teardown provider=%s generation=%s thread=%s",
            self._provider_id,
            generation,
            threading.get_ident(),
        )
        with self._observation_lock:
            self._detach_session_tokens_locked()
            self._detach_manager_tokens_locked()
            self._event_session = None
            self._event_manager = None
            self._observation_active = False

    def _establish_observation(self, generation: int) -> None:
        if self._retired or generation != self._observation_generation:
            return
        logger.info(
            "[MEDIA_EVENT][AFFINITY] establish provider=%s generation=%s thread=%s",
            self._provider_id,
            generation,
            threading.get_ident(),
        )
        on_established = self._event_on_established
        try:
            mgr = self._run_coro_in_isolated_loop(
                lambda: self._MediaManager.request_async()
            )
        except Exception:
            logger.debug("[MEDIA_EVENT] manager request failed", exc_info=True)
            mgr = None
        if mgr is None:
            logger.warning(
                "[MEDIA_EVENT][DEGRADED] GSMTC manager unavailable; native "
                "observation not established (provider=%s)",
                self._provider_id,
            )
            if callable(on_established):
                on_established(False, "manager_unavailable")
            return
        with self._observation_lock:
            if self._retired or generation != self._observation_generation:
                # A stop/retire raced establishment: do not leak a subscription.
                return
            self._event_manager = mgr
            for add_name, remove_name, reason in (
                ("add_current_session_changed", "remove_current_session_changed", "session"),
                ("add_sessions_changed", "remove_sessions_changed", "session"),
            ):
                sub = self._subscribe_event(
                    mgr, add_name, remove_name,
                    self._make_manager_handler(generation, reason),
                )
                if sub is not None:
                    self._manager_tokens.append(sub)
            self._bind_current_session_locked(generation)
            self._observation_active = True
            observed = self._event_session is not None
        logger.info(
            "[MEDIA_EVENT] Native GSMTC observation established provider=%s "
            "manager_events=%d session_bound=%s",
            self._provider_id,
            len(self._manager_tokens),
            observed,
        )
        if callable(on_established):
            on_established(True, "session" if observed else "manager_only")

    def _subscribe_event(self, obj, add_name, remove_name, handler):
        add = getattr(obj, add_name, None)
        remove = getattr(obj, remove_name, None)
        if not callable(add) or not callable(remove):
            logger.debug("[MEDIA_EVENT] event surface missing: %s", add_name)
            return None
        try:
            token = add(handler)
        except Exception:
            logger.debug("[MEDIA_EVENT] subscribe %s failed", add_name, exc_info=True)
            return None
        return (remove, token)

    def _detach_session_tokens_locked(self) -> None:
        for remove, token in self._session_tokens:
            try:
                remove(token)
            except Exception:
                logger.debug("[MEDIA_EVENT] session token detach failed", exc_info=True)
        self._session_tokens = []

    def _detach_manager_tokens_locked(self) -> None:
        for remove, token in self._manager_tokens:
            try:
                remove(token)
            except Exception:
                logger.debug("[MEDIA_EVENT] manager token detach failed", exc_info=True)
        self._manager_tokens = []

    def _bind_current_session_locked(self, generation: int) -> None:
        """Transactionally adopt the provider-matched session's subscriptions.

        Old-session tokens are detached before the new identity is adopted, so a
        stale session can never revive or overwrite the replacement. Callers hold
        ``_observation_lock``.
        """

        self._detach_session_tokens_locked()
        self._event_session = None
        mgr = self._event_manager
        if mgr is None or self._retired or generation != self._observation_generation:
            return
        try:
            session = self._select_media_session(mgr)
        except Exception:
            logger.debug("[MEDIA_EVENT] session selection failed", exc_info=True)
            session = None
        if session is None:
            return
        self._event_session = session
        for add_name, remove_name, reason in (
            ("add_playback_info_changed", "remove_playback_info_changed", "playback"),
            ("add_media_properties_changed", "remove_media_properties_changed", "media_properties"),
            ("add_timeline_properties_changed", "remove_timeline_properties_changed", "timeline"),
        ):
            sub = self._subscribe_event(
                session, add_name, remove_name,
                self._make_session_handler(generation, reason),
            )
            if sub is not None:
                self._session_tokens.append(sub)

    def _make_manager_handler(self, generation: int, reason: str):
        def _handler(_sender, _args) -> None:
            # WinRT may invoke this callback on an arbitrary native thread.  It may
            # only capture the dirty edge and queue any manager/session access back
            # to the retained affinity owner.
            if self._retired or generation != self._observation_generation:
                return
            with self._observation_lock:
                lane = self._observation_lane
            if lane is None or bool(lane.is_stopped):
                return

            def _rebind_and_emit() -> None:
                try:
                    if self._retired or generation != self._observation_generation:
                        return
                    with self._observation_lock:
                        if self._retired or generation != self._observation_generation:
                            return
                        self._bind_current_session_locked(generation)
                    self._emit_dirty(reason, generation)
                except Exception:
                    logger.debug(
                        "[MEDIA_EVENT] manager owner-lane handler failed",
                        exc_info=True,
                    )

            if not lane.submit(_rebind_and_emit):
                logger.debug(
                    "[MEDIA_EVENT] manager dirty edge rejected by stopped affinity lane"
                )
        return _handler

    def _make_session_handler(self, generation: int, reason: str):
        def _handler(_sender, _args) -> None:
            try:
                self._emit_dirty(reason, generation)
            except Exception:
                logger.debug("[MEDIA_EVENT] session handler failed", exc_info=True)
        return _handler

    def _emit_dirty(self, reason: str, generation: int) -> None:
        if self._retired or generation != self._observation_generation:
            return
        on_dirty = self._event_on_dirty
        if callable(on_dirty):
            on_dirty(str(reason))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _run_coro_with_loop(loop, coro_factory, *, on_error=None) -> object:
        """Run one bounded GSMTC coroutine on an already-owned event loop."""

        import asyncio

        async def _runner():
            try:
                coro = coro_factory()
                return await asyncio.wait_for(coro, timeout=2.0)
            except asyncio.TimeoutError:
                logger.debug("[MEDIA] Coroutine timed out, returning None")
                if callable(on_error):
                    on_error("timeout")
                return None
            except MemoryError:
                logger.error("[MEDIA] MemoryError in GSMTC coroutine — returning None")
                if callable(on_error):
                    on_error("MemoryError")
                return None
            except Exception as exc:
                logger.debug("[MEDIA] GSMTC coroutine failed", exc_info=True)
                if callable(on_error):
                    on_error(f"{type(exc).__name__}: {exc}")
                return None

        return loop.run_until_complete(_runner())

    def _run_coro_in_isolated_loop(self, coro_factory, *, on_error=None) -> object:
        """Run a one-off coroutine on a temporary loop.

        This path remains for standalone/tool callers and the one-time retained
        observation setup. The high-frequency Media runtime path uses
        ``_run_coro_on_work_loop`` instead.
        """

        import asyncio

        try:
            loop = asyncio.new_event_loop()
            try:
                asyncio.set_event_loop(loop)
                return self._run_coro_with_loop(loop, coro_factory, on_error=on_error)
            finally:
                try:
                    asyncio.set_event_loop(None)
                except Exception:
                    pass
                try:
                    loop.close()
                except Exception:
                    logger.debug("[MEDIA] Loop close failed")
        except MemoryError:
            logger.error("[MEDIA] MemoryError in GSMTC loop runner — returning None")
            if callable(on_error):
                on_error("MemoryError")
            return None
        except Exception as exc:
            logger.debug("[MEDIA] GSMTC loop runner failed", exc_info=True)
            if callable(on_error):
                on_error(f"{type(exc).__name__}: {exc}")
            return None

    def _run_coro_on_work_loop(self, coro_factory, *, on_error=None) -> object:
        """Run on the retained Media-lane loop, creating it exactly once."""

        import asyncio

        thread_id = threading.get_ident()
        loop = getattr(self, "_work_loop", None)
        if loop is None:
            loop = asyncio.new_event_loop()
            self._work_loop = loop
            self._work_loop_thread_id = thread_id
        elif getattr(self, "_work_loop_thread_id", None) != thread_id:
            logger.error(
                "[MEDIA] retained GSMTC work loop used from wrong thread "
                "owner=%s current=%s",
                self._work_loop_thread_id,
                thread_id,
            )
            if callable(on_error):
                on_error("wrong_thread")
            return None
        try:
            asyncio.set_event_loop(loop)
            return self._run_coro_with_loop(loop, coro_factory, on_error=on_error)
        except Exception as exc:
            logger.debug("[MEDIA] retained GSMTC work loop failed", exc_info=True)
            if callable(on_error):
                on_error(f"{type(exc).__name__}: {exc}")
            return None

    async def _request_media_manager(self, *, retain_work_manager: bool):
        if retain_work_manager:
            thread_id = threading.get_ident()
            if getattr(self, "_work_loop_thread_id", None) != thread_id:
                raise RuntimeError("retained GSMTC manager requested off Media owner thread")
            manager = getattr(self, "_work_manager", None)
            if manager is None:
                manager = await self._MediaManager.request_async()
                self._work_manager = manager
            return manager
        return await self._MediaManager.request_async()

    def close_work_context(self) -> bool:
        """Release retained Media-lane GSMTC objects on their creating thread."""

        import asyncio

        loop = getattr(self, "_work_loop", None)
        if loop is None:
            self._work_manager = None
            self._work_loop_thread_id = None
            return True
        thread_id = threading.get_ident()
        if self._work_loop_thread_id != thread_id:
            logger.error(
                "[MEDIA] refusing wrong-thread GSMTC work-context teardown "
                "owner=%s current=%s",
                self._work_loop_thread_id,
                thread_id,
            )
            return False
        # Drop the WinRT manager on its owner thread before the Proactor closes.
        self._work_manager = None
        try:
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                logger.debug("[MEDIA] GSMTC work-loop asyncgen shutdown failed", exc_info=True)
            loop.close()
        finally:
            try:
                asyncio.set_event_loop(None)
            except Exception:
                pass
            self._work_loop = None
            self._work_loop_thread_id = None
        return True

    def _submit_command(
        self,
        action_name: str,
        coro_factory,
        *,
        operation: str | None = None,
    ) -> bool:
        """Fire-and-forget a transport command on the IO owner.

        The GUI caller never waits for WinRT completion - that synchronous wait
        (via `_run_coroutine`'s `done.wait()`) stalled the GUI event loop on the
        Pause/Play edge, showing up as `dispatch_pending_skips` and a visible
        hitch. Queue admission returns immediately; the provider's Boolean
        result is delivered separately and drives state reconciliation.

        Command dedup is preserved: a duplicate arriving while one command is
        still inflight is dropped, exactly as the old shared inflight guard did -
        but a background status query can no longer drop a user's command.
        """

        if getattr(self, "_retired", False):
            return False
        tm = self._thread_manager
        if tm is None:
            logger.warning(
                "[MEDIA] ThreadManager not injected for GSMTC controller; skipping %s",
                action_name,
            )
            return False
        if self._command_inflight:
            logger.debug(
                "[MEDIA] Dropping %s: a transport command is already inflight",
                action_name,
            )
            return False

        self._command_inflight = True
        provider_operation = str(operation or action_name)
        result_handler = self._command_result_handler

        def _run_and_clear() -> None:
            error_holder: list[str] = []
            try:
                runner = (
                    self._run_coro_on_work_loop
                    if self._work_executor is not None
                    else self._run_coro_in_isolated_loop
                )
                raw_result = runner(
                    coro_factory,
                    on_error=lambda error: error_holder.append(str(error)),
                )
                provider_result = raw_result if isinstance(raw_result, bool) else None
                result = MediaCommandResult(
                    action=action_name,
                    operation=provider_operation,
                    succeeded=provider_result is True,
                    provider_result=provider_result,
                    error=error_holder[-1] if error_holder else "",
                )
                if result.succeeded:
                    logger.info(
                        "[MEDIA] GSMTC command completed action=%s operation=%s result=True",
                        action_name,
                        provider_operation,
                    )
                else:
                    logger.warning(
                        "[MEDIA] GSMTC command rejected action=%s operation=%s "
                        "result=%r error=%s",
                        action_name,
                        provider_operation,
                        provider_result,
                        result.error or "none",
                    )
                if callable(result_handler) and not getattr(self, "_retired", False):
                    result_handler(result)
            finally:
                # Cleared on the IO worker once the WinRT command really finished.
                self._command_inflight = False

        _run_and_clear._srpss_runtime_generation = getattr(
            self, "_runtime_generation", None
        )

        executor = getattr(self, "_work_executor", None)
        if executor is not None:
            try:
                submitted = bool(executor(_run_and_clear))
            except Exception:
                logger.debug("[MEDIA] Media lane rejected %s command", action_name, exc_info=True)
                submitted = False
            if not submitted:
                self._command_inflight = False
            return submitted

        try:
            from core.threading.manager import TaskPriority
            tm.submit_io_task(
                _run_and_clear,
                task_id=(
                    f"media_cmd_{getattr(self, '_task_owner_id', f'{id(self):x}')}_"
                    f"{action_name}"
                ),
                priority=TaskPriority.HIGH,
                category="media_command",
            )
        except Exception:
            self._command_inflight = False
            logger.debug("[MEDIA] Failed to submit %s command", action_name, exc_info=True)
            return False
        return True

    def _run_coroutine(self, coro_factory, *, already_on_io_worker: bool = False):
        """Run an async coroutine in an isolated event loop.

        Args:
            coro_factory: Callable that returns a fresh coroutine object.
                         This prevents "cannot reuse already awaited coroutine" errors.

        This avoids interfering with any existing asyncio usage.
        Failures are logged and result in None.

        IMPORTANT: UI callers are isolated on the ThreadManager IO pool.
        An owner that is already executing on that pool may opt into the
        direct bounded path, avoiding a nested submission/wait cycle.
        Inflight checking prevents query pileup in either path.
        """

        if getattr(self, "_retired", False):
            return None
        tm = self._thread_manager
        if tm is None:
            logger.warning("[MEDIA] ThreadManager not injected for GSMTC controller; skipping coroutine")
            return None

        done = threading.Event()
        holder: dict[str, object] = {"result": None}

        def _run_in_loop() -> object:
            runner = (
                self._run_coro_on_work_loop
                if already_on_io_worker
                else self._run_coro_in_isolated_loop
            )
            return runner(coro_factory)

        _run_in_loop._srpss_runtime_generation = getattr(
            self, "_runtime_generation", None
        )

        if already_on_io_worker:
            if self._gsmc_inflight:
                return None
            self._gsmc_inflight = True
            try:
                return _run_in_loop()
            finally:
                self._gsmc_inflight = False

        def _on_done(task_result) -> None:
            try:
                holder["result"] = getattr(task_result, "result", None)
            except Exception as exc:
                logger.debug("[MEDIA] Exception suppressed: %s", exc)
                holder["result"] = None
            finally:
                done.set()

        # Prevent piling up stuck WinRT calls: allow only one inflight query per controller.
        if self._gsmc_inflight:
            return None
        self._gsmc_inflight = True

        try:
            try:
                from core.threading.manager import TaskPriority
                tm.submit_io_task(
                    _run_in_loop,
                    task_id=(
                        "media_gsmtc_query_"
                        f"{getattr(self, '_task_owner_id', f'{id(self):x}')}"
                    ),
                    priority=TaskPriority.HIGH,
                    callback=_on_done,
                    category="media_query",
                )
            except Exception:
                logger.debug("[MEDIA] Failed to submit GSMTC query task", exc_info=True)
                return None

            if not done.wait(timeout=2.5):
                logger.debug("[MEDIA] GSMTC query hard-timeout, returning None")
                return None

            return holder.get("result")
        finally:
            self._gsmc_inflight = False

    @staticmethod
    def _session_source_id(session) -> str:
        try:
            app_id = getattr(session, "source_app_user_model_id", None)
            return app_id if isinstance(app_id, str) else ""
        except Exception:
            return ""

    @classmethod
    def _session_source_id_for_log(cls, session) -> str:
        """Return one bounded source identity for diagnostics only."""

        source_id = cls._session_source_id(session)
        if not source_id:
            return "<none>"
        return source_id[:260]

    @classmethod
    def _session_source_ids_for_log(cls, sessions, *, limit: int = 16) -> list[str]:
        """Return a bounded diagnostic snapshot of enumerated source ids."""

        bounded_limit = max(1, int(limit))
        values = [
            cls._session_source_id_for_log(session)
            for session in sessions[:bounded_limit]
        ]
        remaining = len(sessions) - len(values)
        if remaining > 0:
            values.append(f"<{remaining} more>")
        return values

    def _select_media_session_for_providers(
        self,
        mgr,
        provider_ids: Iterable[str],
    ) -> tuple[Optional[str], object | None]:
        """Select one provider/session from a single GSMTC enumeration.

        Playing sessions win across the primary/fallback chain, with provider
        order breaking ties. If nothing is playing, provider order remains
        authoritative and a matching current session wins within that provider.
        This lets an actively playing browser take over from a stale/paused
        desktop provider without changing single-provider selection semantics.
        """

        providers: list[str] = []
        for value in provider_ids:
            normalized = normalize_provider_id(value)
            if normalized is not None and normalized not in providers:
                providers.append(normalized)
        if not providers:
            logger.debug("[MEDIA] No registered provider supplied for GSMTC selection")
            return None, None

        try:
            get_sessions = getattr(mgr, "get_sessions", None)
            maybe_sessions = get_sessions() if callable(get_sessions) else None
            sessions = list(maybe_sessions) if maybe_sessions is not None else []
        except Exception:
            logger.debug("[MEDIA] Failed to enumerate media sessions", exc_info=True)
            sessions = []

        if is_verbose_logging():
            try:
                logger.debug(
                    "[MEDIA] GSMTC sessions: %s",
                    self._session_source_ids_for_log(sessions),
                )
            except Exception:
                logger.debug("[MEDIA] Failed to describe GSMTC sessions", exc_info=True)

        try:
            get_current_session = getattr(mgr, "get_current_session", None)
            current_session = get_current_session() if callable(get_current_session) else None
        except Exception:
            logger.debug("[MEDIA] Failed to read current media session", exc_info=True)
            current_session = None

        if is_verbose_logging():
            logger.debug(
                "[MEDIA] GSMTC current session: %s",
                self._session_source_id_for_log(current_session),
            )

        def _is_playing(session) -> bool:
            try:
                playback_info = session.get_playback_info()
                return self._map_status(playback_info.playback_status) == MediaPlaybackState.PLAYING
            except Exception:
                return False

        def _matching_sessions(provider_id: str) -> list[object]:
            matches: list[object] = []
            if (
                current_session is not None
                and provider_matches_source_app_user_model_id(
                    provider_id,
                    self._session_source_id(current_session),
                )
            ):
                matches.append(current_session)
            for session in sessions:
                if session is current_session:
                    continue
                if provider_matches_source_app_user_model_id(
                    provider_id,
                    self._session_source_id(session),
                ):
                    matches.append(session)
            return matches

        matches_by_provider = {
            provider_id: _matching_sessions(provider_id)
            for provider_id in providers
        }

        # Active playback outranks a stale/paused higher-priority provider.
        # Provider order remains the tie-breaker when more than one source is
        # actively playing.
        for provider_id in providers:
            playing_sessions = [
                session
                for session in matches_by_provider[provider_id]
                if _is_playing(session)
            ]
            if not playing_sessions:
                continue
            if current_session in playing_sessions:
                return provider_id, current_session
            return provider_id, min(
                playing_sessions,
                key=lambda session: self._session_source_id(session).casefold(),
            )

        # Nothing is playing: preserve the original provider-order/current
        # semantics so a paused configured provider remains stable.
        for provider_id in providers:
            matching_sessions = matches_by_provider[provider_id]
            if not matching_sessions:
                continue
            if current_session in matching_sessions:
                return provider_id, current_session
            return provider_id, min(
                matching_sessions,
                key=lambda session: self._session_source_id(session).casefold(),
            )

        if sessions:
            logger.debug(
                "[MEDIA] No %s session among %d GSMTC sessions: %s",
                "/".join(providers),
                len(sessions),
                self._session_source_ids_for_log(sessions),
            )
        else:
            logger.debug("[MEDIA] No %s GSMTC session found (0 sessions)", "/".join(providers))
        return None, None

    def _select_media_session(self, mgr):
        """Compatibility owner for controls and single-provider callers."""

        _provider, session = self._select_media_session_for_providers(
            mgr,
            (self._provider_id,) if self._provider_id is not None else (),
        )
        return session

    def _map_status(self, status) -> MediaPlaybackState:
        try:
            ps = self._PlaybackStatus
            if ps is None:
                return MediaPlaybackState.UNKNOWN
            # Direct enum comparison (works for Spotify)
            if status == ps.PLAYING:
                return MediaPlaybackState.PLAYING
            if status == ps.PAUSED:
                return MediaPlaybackState.PAUSED
            if status == ps.STOPPED:
                return MediaPlaybackState.STOPPED
            # Value/int fallback (MusicBee GSMTC may report as .value or raw int)
            status_val = getattr(status, "value", None)
            if status_val is None:
                try:
                    status_val = int(status)
                except (TypeError, ValueError):
                    status_val = None
            if status_val is not None:
                for member, mapped in (
                    (ps.PLAYING, MediaPlaybackState.PLAYING),
                    (ps.PAUSED, MediaPlaybackState.PAUSED),
                    (ps.STOPPED, MediaPlaybackState.STOPPED),
                ):
                    ref = getattr(member, "value", None)
                    if ref is None:
                        try:
                            ref = int(member)
                        except (TypeError, ValueError):
                            continue
                    if status_val == ref:
                        return mapped
            logger.debug("[MEDIA] Unknown playback status: %r (type=%s)", status, type(status).__name__)
            return MediaPlaybackState.UNKNOWN
        except Exception as _:
            return MediaPlaybackState.UNKNOWN

    @staticmethod
    def _timespan_to_milliseconds(value) -> Optional[int]:
        """Convert a WinRT TimeSpan/timedelta-like value to milliseconds."""

        total_seconds = getattr(value, "total_seconds", None)
        if not callable(total_seconds):
            return None
        try:
            seconds = float(total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(seconds):
            return None
        return int(round(seconds * 1000.0))

    @classmethod
    def _normalize_timeline(cls, timeline) -> tuple[Optional[int], Optional[int]]:
        """Return a bounded relative position/duration pair from GSMTC."""

        if timeline is None:
            return None, None
        start_ms = cls._timespan_to_milliseconds(getattr(timeline, "start_time", None))
        end_ms = cls._timespan_to_milliseconds(getattr(timeline, "end_time", None))
        position_ms = cls._timespan_to_milliseconds(getattr(timeline, "position", None))
        if start_ms is None or end_ms is None or position_ms is None:
            return None, None
        duration_ms = end_ms - start_ms
        if duration_ms <= 0:
            return None, None
        relative_position_ms = max(0, min(duration_ms, position_ms - start_ms))
        return relative_position_ms, duration_ms

    # ------------------------------------------------------------------
    # BaseMediaController API
    # ------------------------------------------------------------------
    def _get_current_track_for_providers(
        self,
        provider_ids: Iterable[str],
        *,
        already_on_io_worker: bool,
        reuse_artwork_identity: tuple[str, str, str, str, str] | None = None,
        read_artwork: bool = True,
    ) -> tuple[Optional[str], Optional[MediaTrackInfo]]:  # pragma: no cover - requires winrt
        if (
            getattr(self, "_retired", False)
            or not self._available
            or self._MediaManager is None
        ):
            return None, None

        providers = tuple(
            provider_id
            for provider_id in (
                normalize_provider_id(value) for value in provider_ids
            )
            if provider_id is not None
        )
        if not providers:
            return None, None

        async def _query():
            mgr = await self._request_media_manager(
                retain_work_manager=already_on_io_worker,
            )
            if mgr is None:
                return None

            try:
                selected_provider, session = self._select_media_session_for_providers(
                    mgr,
                    providers,
                )
            except Exception:
                logger.debug(
                    "[MEDIA] Failed to select %s session",
                    "/".join(providers),
                    exc_info=True,
                )
                selected_provider = None
                session = None

            if session is None:
                return None

            props = None
            try:
                props = await session.try_get_media_properties_async()
            except Exception:
                logger.debug("[MEDIA] Failed to get media properties", exc_info=True)

            if props is not None and is_verbose_logging():
                try:
                    logger.debug(
                        "[MEDIA] Raw media properties: title=%r, artist=%r, album=%r",
                        getattr(props, "title", None),
                        getattr(props, "artist", None),
                        getattr(props, "album_title", None),
                    )
                except Exception:
                    logger.debug("[MEDIA] Failed to log media properties", exc_info=True)

            try:
                playback_info = session.get_playback_info()
                status = playback_info.playback_status
                controls = getattr(playback_info, "controls", None)
            except Exception:
                logger.debug("[MEDIA] Failed to read playback info", exc_info=True)
                status = None
                controls = None

            info = MediaTrackInfo()
            info.source_app_user_model_id = self._session_source_id(session)
            try:
                timeline = session.get_timeline_properties()
                info.position_ms, info.duration_ms = self._normalize_timeline(timeline)
            except Exception:
                logger.debug("[MEDIA] Failed to read timeline properties", exc_info=True)
            if props is not None:
                try:
                    info.title = (props.title or "").strip()[:256]
                    info.artist = (props.artist or "").strip()[:256]
                    info.album = (getattr(props, "album_title", "") or "").strip()[:256]
                    info.album_artist = (getattr(props, "album_artist", "") or "").strip()[:256]
                except Exception as _:
                    if is_verbose_logging():
                        logger.debug("[MEDIA] Failed to normalize media properties", exc_info=True)

            if status is not None:
                info.state = self._map_status(status)

            try:
                if controls is not None:
                    info.can_play = bool(getattr(controls, "is_play_enabled", False))
                    info.can_pause = bool(getattr(controls, "is_pause_enabled", False))
                    info.can_toggle_play_pause = bool(
                        getattr(controls, "is_play_pause_toggle_enabled", False)
                    )
                    if info.state == MediaPlaybackState.PLAYING:
                        info.can_play_pause = bool(
                            info.can_pause or info.can_toggle_play_pause
                        )
                    elif info.state in (
                        MediaPlaybackState.PAUSED,
                        MediaPlaybackState.STOPPED,
                    ):
                        info.can_play_pause = bool(
                            info.can_play or info.can_toggle_play_pause
                        )
                    else:
                        info.can_play_pause = bool(
                            info.can_play
                            or info.can_pause
                            or info.can_toggle_play_pause
                        )
                    info.can_next = bool(getattr(controls, "is_next_enabled", False))
                    info.can_previous = bool(getattr(controls, "is_previous_enabled", False))
                    info.can_seek = bool(
                        getattr(controls, "is_playback_position_enabled", False)
                    )
            except Exception:
                logger.debug("[MEDIA] Failed to read control capabilities", exc_info=True)

            # Optional album artwork thumbnail. Nobody shows it, or the caller
            # already holds this track's payload when the identity matches
            # (timeline-only edge).
            try:
                if not read_artwork or (
                    reuse_artwork_identity is not None
                    and media_track_identity(info) == reuse_artwork_identity
                ):
                    thumb_ref = None
                else:
                    thumb_ref = getattr(props, "thumbnail", None)
                if thumb_ref is not None:
                    try:
                        from winrt.windows.storage.streams import DataReader  # type: ignore[import]
                    except Exception:
                        logger.debug("[MEDIA] DataReader import failed")
                        DataReader = None  # type: ignore[assignment]

                    if DataReader is not None:
                        stream = await thumb_ref.open_read_async()
                        if stream is not None:
                            try:
                                size = int(getattr(stream, "size", 0))
                            except Exception:
                                logger.debug("[MEDIA] Failed to get stream size")
                                size = 0
                            if size > 0:
                                max_bytes = 8 * 1024 * 1024
                                requested = min(size, max_bytes)
                                reader = DataReader(stream)
                                loaded = await reader.load_async(requested)
                                actual = int(loaded) if loaded is not None else 0
                                if actual <= 0:
                                    try:
                                        actual = int(getattr(reader, "unconsumed_buffer_length", 0))
                                    except Exception:
                                        actual = 0
                                logger.debug(
                                    "[MEDIA] Thumbnail stream: reported=%d requested=%d loaded=%d",
                                    size, requested, actual,
                                )
                                if actual > 0:
                                    buf = bytearray(actual)
                                    reader.read_bytes(buf)
                                    info.artwork = bytes(buf)
                                else:
                                    logger.debug("[MEDIA] Thumbnail stream loaded 0 bytes (reported size=%d)", size)
                                try:
                                    reader.close()
                                except Exception:
                                    pass
            except Exception:
                logger.debug("[MEDIA] Failed to read artwork thumbnail", exc_info=True)

            if is_verbose_logging():
                try:
                    state_val = info.state.value if isinstance(info.state, MediaPlaybackState) else str(info.state)
                    logger.debug(
                        "[MEDIA] Track snapshot: state=%s, title=%r, artist=%r, album=%r",
                        state_val,
                        getattr(info, "title", None),
                        getattr(info, "artist", None),
                        getattr(info, "album", None),
                    )
                except Exception:
                    logger.debug("[MEDIA] Failed to log track snapshot", exc_info=True)

            return selected_provider, info

        import time
        result = self._run_coroutine(
            lambda: _query(),
            already_on_io_worker=already_on_io_worker,
        )
        
        if (
            isinstance(result, tuple)
            and len(result) == 2
            and isinstance(result[1], MediaTrackInfo)
        ):
            selected_provider, info = result
            # Cache only the controller's own provider. A fallback snapshot is
            # handed to the replacement controller after the UI-side switch.
            if selected_provider == self._provider_id:
                self._last_valid_info = info
                self._last_valid_info_ts = time.monotonic()
            return selected_provider, info
        
        # Result is None (timeout or no session)
        # Check if we have cached info within TTL - return it instead of None
        if self._last_valid_info is not None:
            age = time.monotonic() - self._last_valid_info_ts
            if age < self._timeout_cache_ttl:
                logger.debug("[MEDIA] Using cached info (age=%.1fs) after timeout/None", age)
                return self._provider_id, self._last_valid_info
            else:
                # Cache expired - clear it
                logger.debug("[MEDIA] Cached info expired (age=%.1fs > %.1fs TTL)", age, self._timeout_cache_ttl)
                self._last_valid_info = None
        
        return None, None

    def get_current_track(self) -> Optional[MediaTrackInfo]:  # pragma: no cover - requires winrt
        """Return this controller's provider snapshot from any caller thread."""

        _provider, info = self._get_current_track_for_providers(
            (self._provider_id,) if self._provider_id is not None else (),
            already_on_io_worker=False,
        )
        return info

    def get_current_track_from_io_worker(
        self,
        fallback_providers: Iterable[str] = (),
        *,
        reuse_artwork_identity: tuple[str, str, str, str, str] | None = None,
        read_artwork: bool = True,
    ) -> tuple[Optional[str], Optional[MediaTrackInfo]]:
        """Query primary and fallback providers once from an owned IO worker.

        This path performs one bounded WinRT request/session enumeration and
        never submits another task to the same executor. With
        ``reuse_artwork_identity`` the thumbnail stream is skipped when the
        freshly read track has exactly that identity (``artwork`` stays None),
        and without ``read_artwork`` always.
        """

        provider_ids: list[str] = []
        if self._provider_id is not None:
            provider_ids.append(self._provider_id)
        for value in fallback_providers:
            normalized = normalize_provider_id(value)
            if normalized is not None and normalized not in provider_ids:
                provider_ids.append(normalized)
        return self._get_current_track_for_providers(
            provider_ids,
            already_on_io_worker=True,
            reuse_artwork_identity=reuse_artwork_identity,
            read_artwork=read_artwork,
        )

    def _invoke_simple_action(
        self,
        action_name: str,
        coro_factory,
        *,
        operation: str | None = None,
    ) -> bool:
        if (
            getattr(self, "_retired", False)
            or not self._available
            or self._MediaManager is None
        ):
            return False

        async def _act():
            mgr = await self._request_media_manager(
                retain_work_manager=self._work_executor is not None,
            )
            if mgr is None:
                return False

            # Send controls to the same provider-filtered session that
            # `get_current_track` uses, not whatever
            # `get_current_session()` happens to return.
            try:
                session = self._select_media_session(mgr)
            except Exception:
                logger.debug("[MEDIA] Failed to select %s session for %s", self._app_filter, action_name, exc_info=True)
                session = None
            if session is None:
                return False
            return bool(await coro_factory(session))

        # Fire-and-forget: the GUI must not block on WinRT completion.
        return self._submit_command(
            action_name,
            lambda: _act(),
            operation=operation,
        )

    def play_pause(
        self,
        desired_state: MediaPlaybackState | None = None,
    ) -> bool:  # pragma: no cover - requires winrt
        info = self._last_valid_info
        if desired_state == MediaPlaybackState.PLAYING and (
            info is None or info.can_play
        ):
            return self._invoke_simple_action(
                "play_pause",
                lambda s: s.try_play_async(),
                operation="play",
            )
        if desired_state == MediaPlaybackState.PAUSED and (
            info is None or info.can_pause
        ):
            return self._invoke_simple_action(
                "play_pause",
                lambda s: s.try_pause_async(),
                operation="pause",
            )
        return self._invoke_simple_action(
            "play_pause",
            lambda s: s.try_toggle_play_pause_async(),
            operation="toggle_play_pause",
        )

    def next(self) -> bool:  # pragma: no cover - requires winrt
        return self._invoke_simple_action("next", lambda s: s.try_skip_next_async())

    def previous(self) -> bool:  # pragma: no cover - requires winrt
        return self._invoke_simple_action("previous", lambda s: s.try_skip_previous_async())

    def seek_fraction(self, fraction: float) -> bool:  # pragma: no cover - requires winrt
        """Seek the selected provider session without blocking the GUI caller."""

        try:
            parsed_fraction = float(fraction)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(parsed_fraction):
            return False
        bounded_fraction = max(0.0, min(1.0, parsed_fraction))

        async def _seek(session):
            timeline = session.get_timeline_properties()
            start_ms = self._timespan_to_milliseconds(
                getattr(timeline, "start_time", None)
            )
            end_ms = self._timespan_to_milliseconds(
                getattr(timeline, "end_time", None)
            )
            if start_ms is None or end_ms is None or end_ms <= start_ms:
                return False
            target_ms = start_ms + int(
                round((end_ms - start_ms) * bounded_fraction)
            )
            # WinRT playback positions use 100 ns ticks.
            return await session.try_change_playback_position_async(
                target_ms * 10_000
            )

        return self._invoke_simple_action("seek", _seek)

def create_media_controller(thread_manager=None, app_filter: str = "spotify") -> BaseMediaController:
    """Factory that returns the best available media controller.

    On Windows this prefers the GSMTC-based controller and falls back
    to a NoOp controller when unavailable so that callers never have to
    branch on platform or dependency details.

    Args:
        thread_manager: Engine-owned ThreadManager for async IO.
        app_filter: Registered media-provider id.
    """

    from core import platform_paths

    if not platform_paths.IS_WINDOWS:
        from core.media.mpris_controller import create_mpris_controller

        return create_mpris_controller(thread_manager=thread_manager, app_filter=app_filter)

    try:
        controller = WindowsGlobalMediaController(thread_manager=thread_manager, app_filter=app_filter)
        if getattr(controller, "_available", False):
            return controller
    except Exception:
        logger.debug("[MEDIA] Failed to initialize WindowsGlobalMediaController", exc_info=True)

    logger.info("[MEDIA] Falling back to NoOpMediaController")
    controller = NoOpMediaController(thread_manager=thread_manager)
    return controller
