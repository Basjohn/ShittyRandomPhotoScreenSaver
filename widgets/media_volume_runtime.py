"""Shared presentation-neutral app-volume ownership for Media.

``MediaVolumeRuntimeService`` is a per-display lease.  Production leases in
one runtime generation join a single owner for the Core Audio controller,
accepted provider/process target, read/write generations, optimistic level and
write debounce. Retained Quick remains the presentation/input consumer.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Any, Callable
import weakref

from core.logging.logger import get_logger, is_verbose_logging
from core.media.provider_registry import (
    get_provider_process_exe_name_for_source,
    preserve_provider_setting,
    provider_supports_app_volume,
)
from core.threading.manager import ThreadManager
from widgets.runtime_lease import RuntimeLease, SharedOwners, SharedRuntimeOwner

logger = get_logger(__name__)


@dataclass(frozen=True)
class MediaVolumeRuntimeSnapshot:
    """One coherent app-volume revision projected to active presenters."""

    revision: int
    provider: str
    browser_process: str | None
    supported: bool
    available: bool
    level: float
    source: str


VolumeControllerFactory = Callable[[str], Any]


def _create_volume_controller(provider: str) -> Any:
    # Keep pycaw/controller implementation dormant until this service is built.
    from core import platform_paths

    if not platform_paths.IS_WINDOWS:
        from core.media.pulse_volume import PulseAppVolumeController

        return PulseAppVolumeController(provider=provider)
    from core.media.spotify_volume import SpotifyVolumeController

    return SpotifyVolumeController(provider=provider)


class _SharedMediaVolumeRuntimeOwner(SharedRuntimeOwner):
    """One runtime-generation app-volume controller and state authority."""

    name = "Media volume"
    owners: SharedOwners[_SharedMediaVolumeRuntimeOwner] = SharedOwners()

    _READ_THROTTLE_SEC = 1.25
    _WRITE_DEBOUNCE_MS = 80

    def __init__(
        self,
        *,
        provider: str,
        thread_manager: Any,
        runtime_generation: Any,
        controller_factory: VolumeControllerFactory = _create_volume_controller,
    ) -> None:
        super().__init__(thread_manager=thread_manager, runtime_generation=runtime_generation)
        self._provider = preserve_provider_setting(provider)
        self._controller_lock = threading.Lock()
        try:
            self._controller = controller_factory(self._provider)
        except Exception:
            logger.error(
                "[MEDIA_VOLUME_RUNTIME] Controller construction failed closed",
                exc_info=True,
            )
            self._controller = None

        self._owner_generation = 0
        self._target_generation = 0
        self._read_request_id = 0
        self._read_in_flight_request = 0
        self._last_read_request_ts = 0.0
        self._debounce_token = 0
        self._pending_volume: float | None = None
        self._write_request_id = 0

        self._browser_process: str | None = None
        self._last_session_source_identity = ""
        self._session_listener = None
        self._supported = False
        self._available = self._controller_is_available()
        self._level = 1.0
        self._revision = 0
        self._source = "initial"
        self._configure_target(self._provider, "")
        self._publish(source="initial", notify=False)

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def controller(self) -> Any:
        """Read-only diagnostic for focused owner-cardinality tests."""

        return self._controller

    @property
    def owner_generation(self) -> int:
        return self._owner_generation

    @property
    def target_generation(self) -> int:
        return self._target_generation

    @property
    def read_request_id(self) -> int:
        return self._read_request_id

    @property
    def write_request_id(self) -> int:
        return self._write_request_id

    @property
    def pending_volume(self) -> float | None:
        return self._pending_volume

    def current_snapshot(self) -> MediaVolumeRuntimeSnapshot:
        return MediaVolumeRuntimeSnapshot(
            revision=self._revision,
            provider=self._provider,
            browser_process=self._browser_process,
            supported=self._supported,
            available=self._available,
            level=self._level,
            source=self._source,
        )

    def attach(self, lease: "MediaVolumeRuntimeService") -> None:
        super().attach(lease)
        if lease.configured_provider != self._provider:
            logger.warning(
                "[MEDIA_VOLUME_RUNTIME] Joining canonical provider %s with stale %s",
                self._provider,
                lease.configured_provider,
            )

    def activate(self, lease: "MediaVolumeRuntimeService") -> bool:
        if self._retired or lease not in self._leases:
            return False
        if self._thread_manager is None:
            logger.error("[MEDIA_VOLUME_RUNTIME] Cannot start shared owner without ThreadManager")
            return False
        self._active_leases.add(lease)
        started_owner = False
        if not self._running:
            from core.media.media_native_trace import trace_media_native_stage

            trace_media_native_stage(
                component="spotify_volume",
                stage="owner_activate_begin",
                generation=self._runtime_generation,
            )
            self._running = True
            self._owner_generation += 1
            started_owner = True
            trace_media_native_stage(
                component="spotify_volume",
                stage="owner_activate_complete",
                generation=self._runtime_generation,
            )
        lease._deliver_snapshot(self.current_snapshot())
        if started_owner:
            self.request_sync(force=True)
        return True

    def deactivate(self, lease: "MediaVolumeRuntimeService") -> None:
        self._active_leases.discard(lease)
        if list(self._active_leases) or not self._running:
            return
        self._running = False
        self._stop_session_listener()
        self._owner_generation += 1
        self._invalidate_pending_work()

    def set_provider(self, provider: object) -> bool:
        normalized = preserve_provider_setting(provider)
        if normalized == self._provider:
            return False
        self._provider = normalized
        self._browser_process = None
        self._last_session_source_identity = ""
        self._stop_session_listener()
        self._invalidate_target()
        self._configure_target(normalized, "")
        self._publish(source="provider")
        if self._running:
            self.request_sync(force=True)
        return True

    def set_runtime_source(
        self, provider: object, source_app_user_model_id: object
    ) -> bool:
        normalized = preserve_provider_setting(provider)
        if normalized != self._provider:
            return False
        if normalized != "spotify_browser":
            # Desktop provider identification remains exact. When the initial
            # lease started before a local audio session existed, a later
            # source-identity event can admit the listener once, without
            # a retry timer or scanning during playback/render updates.
            from core.media.provider_registry import provider_matches_source_app_user_model_id
            identity = str(source_app_user_model_id or "").strip().casefold()
            if not identity or not provider_matches_source_app_user_model_id(normalized, identity):
                return False
            if identity == getattr(self, "_last_session_source_identity", ""):
                return False
            self._last_session_source_identity = identity
            if self._running and self._session_listener is None:
                self._start_session_listener()
            return False
        browser_process = get_provider_process_exe_name_for_source(
            normalized, source_app_user_model_id
        )
        if (
            browser_process == self._browser_process
            and self._supported == (browser_process is not None)
        ):
            return False
        self._stop_session_listener()
        self._invalidate_target()
        configured = self._configure_target(normalized, source_app_user_model_id)
        self._browser_process = browser_process if configured else None
        self._publish(source="runtime_target")
        if self._running and self._supported:
            self.request_sync(force=True)
        return True

    def request_sync(self, *, force: bool = False) -> bool:
        if not self._running or not self._supported or not self._available:
            return False
        now = time.monotonic()
        if not force and now - self._last_read_request_ts < self._READ_THROTTLE_SEC:
            return False
        self._last_read_request_ts = now
        # Source-driven admission only: a selected session may have appeared
        # since activation. A successful listener is never re-enumerated.
        self._start_session_listener()
        self._read_request_id += 1
        request_id = self._read_request_id
        self._read_in_flight_request = request_id
        owner_generation = self._owner_generation
        target_generation = self._target_generation

        if self._thread_manager is None:
            return False

        owner_ref = weakref.ref(self)

        def _read() -> float | None:
            owner = owner_ref()
            if owner is None:
                return None
            return owner._read_volume_for_target(target_generation)

        _read._srpss_runtime_generation = self._runtime_generation

        def _result(task_result: Any) -> None:
            value = None
            try:
                if getattr(task_result, "success", False):
                    value = getattr(task_result, "result", None)
            except Exception:
                value = None

            def _apply() -> None:
                owner = owner_ref()
                if owner is not None:
                    owner._accept_read(
                        value, owner_generation, target_generation, request_id
                    )

            _apply._srpss_runtime_generation = self._runtime_generation
            if not ThreadManager.run_on_ui_thread(_apply):
                owner = owner_ref()
                if owner is not None and owner._read_in_flight_request == request_id:
                    owner._read_in_flight_request = 0

        _result._srpss_runtime_generation = self._runtime_generation
        try:
            self._thread_manager.submit_io_task(
                _read,
                callback=_result,
                category="media_volume_read",
            )
        except Exception:
            if self._read_in_flight_request == request_id:
                self._read_in_flight_request = 0
            logger.error("[MEDIA_VOLUME_RUNTIME] Failed to schedule volume read", exc_info=True)
            return False
        return True

    def set_volume_optimistic(self, level: float) -> bool:
        if not self._running or not self._supported or not self._available:
            return False
        clamped = float(max(0.0, min(1.0, level)))
        self._level = clamped
        self._publish(source="optimistic")
        self._pending_volume = clamped
        self._debounce_token += 1
        token = self._debounce_token
        owner_generation = self._owner_generation
        target_generation = self._target_generation
        owner_ref = weakref.ref(self)

        def _flush() -> None:
            owner = owner_ref()
            if owner is not None:
                owner._flush_pending(
                    token=token,
                    owner_generation=owner_generation,
                    target_generation=target_generation,
                )

        _flush._srpss_runtime_generation = self._runtime_generation
        ThreadManager.single_shot(self._WRITE_DEBOUNCE_MS, _flush)
        return True

    def retire(self) -> None:
        if self._retired:
            return
        self._running = False
        self._retired = True
        self._stop_session_listener()
        self._owner_generation += 1
        self._invalidate_pending_work()
        self._active_leases.clear()
        self._leases.clear()
        self._controller = None
        self._thread_manager = None
        self.owners.drop(self)

    def _controller_is_available(self) -> bool:
        controller = self._controller
        if controller is None:
            return False
        try:
            return bool(controller.is_available())
        except Exception:
            return False

    def _configure_target(self, provider: str, source_id: object) -> bool:
        controller = self._controller
        configured = False
        if controller is not None:
            try:
                with self._controller_lock:
                    configured = bool(
                        controller.configure_volume_target(provider, source_id)
                    )
            except Exception:
                logger.debug(
                    "[MEDIA_VOLUME_RUNTIME] Target configuration failed",
                    exc_info=True,
                )
        if provider == "spotify_browser" and get_provider_process_exe_name_for_source(
            provider, source_id
        ) is None:
            configured = False
        self._available = self._controller_is_available()
        self._supported = bool(
            configured
            and (
                provider_supports_app_volume(provider)
                or provider == "spotify_browser"
            )
        )
        return configured

    def _invalidate_target(self) -> None:
        self._target_generation += 1
        self._invalidate_pending_work()

    def _invalidate_pending_work(self) -> None:
        self._read_request_id += 1
        self._read_in_flight_request = 0
        self._debounce_token += 1
        self._pending_volume = None

    def _read_volume_for_target(self, target_generation: int) -> float | None:
        controller = self._controller
        if controller is None:
            return None
        try:
            with self._controller_lock:
                if (
                    self._retired
                    or not self._running
                    or target_generation != self._target_generation
                ):
                    return None
                # H1 diagnostic: the pycaw/Core Audio enumeration runs on an IO
                # worker; record that thread once per owner because the evidence
                # ends on "comtypes/Core Audio release" during replacement.
                from core.media.media_native_trace import trace_media_native_stage

                trace_media_native_stage(
                    component="spotify_volume",
                    stage="core_audio_enumerate",
                    generation=self._runtime_generation,
                )
                return controller.get_volume()
        except Exception:
            logger.debug("[MEDIA_VOLUME_RUNTIME] Volume read failed", exc_info=True)
            return None

    def _accept_read(
        self,
        value: Any,
        owner_generation: int,
        target_generation: int,
        request_id: int,
    ) -> None:
        if self._read_in_flight_request == request_id:
            self._read_in_flight_request = 0
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or target_generation != self._target_generation
            or request_id != self._read_request_id
            or self._pending_volume is not None
            or not isinstance(value, float)
        ):
            return
        bounded = float(max(0.0, min(1.0, value)))
        if abs(bounded - self._level) <= 0.000001:
            return
        self._level = bounded
        self._publish(source="read")

    def _flush_pending(
        self,
        *,
        token: int,
        owner_generation: int,
        target_generation: int,
    ) -> None:
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or target_generation != self._target_generation
            or token != self._debounce_token
        ):
            return
        level = self._pending_volume
        self._pending_volume = None
        if level is None:
            return
        self._write_request_id += 1
        request_id = self._write_request_id

        if self._thread_manager is None:
            return

        owner_ref = weakref.ref(self)

        def _write() -> bool:
            owner = owner_ref()
            if owner is None:
                return False
            return owner._write_volume_for_target(
                level,
                owner_generation,
                target_generation,
                request_id,
            )

        _write._srpss_runtime_generation = self._runtime_generation
        try:
            self._thread_manager.submit_io_task(
                _write,
                category="media_volume_write",
            )
        except Exception:
            logger.error("[MEDIA_VOLUME_RUNTIME] Failed to schedule volume write", exc_info=True)

    def _write_volume_for_target(
        self,
        level: float,
        owner_generation: int,
        target_generation: int,
        request_id: int,
    ) -> bool:
        controller = self._controller
        if controller is None:
            return False
        try:
            with self._controller_lock:
                if (
                    self._retired
                    or not self._running
                    or owner_generation != self._owner_generation
                    or target_generation != self._target_generation
                    or request_id != self._write_request_id
                ):
                    return False
                result = bool(controller.set_volume(level))
                if is_verbose_logging():
                    logger.debug(
                        "[MEDIA_VOLUME_RUNTIME] set_volume %.2f -> %s", level, result
                    )
                return result
        except Exception:
            logger.debug("[MEDIA_VOLUME_RUNTIME] Volume write failed", exc_info=True)
            return False

    def _start_session_listener(self) -> None:
        """Activate at most one selected-session callback per shared owner.

        A failed/no-session binding is retried only at a later source-driven
        sync or explicit lifecycle change, never by a timer or scan loop.
        A controller without process targets gets none.
        """
        if (self._retired or not self._running or not self._supported
                or not self._available or self._session_listener is not None):
            return
        targets = getattr(self._controller, "process_targets", ())
        if not targets:
            return
        try:
            from core import platform_paths

            if platform_paths.IS_WINDOWS:
                from core.media.session_volume_listener import SessionVolumeListener
            else:
                from core.media.pulse_volume import PulseSessionVolumeListener as SessionVolumeListener
            listener = SessionVolumeListener(
                on_volume=self._on_session_volume,
                on_disconnected=self._on_session_disconnected,
            )
            if listener.start(tuple(targets)):
                self._session_listener = listener
            else:
                listener.close()
        except Exception:
            # A failed listener must not retire the working volume controller.
            logger.debug("[MEDIA_VOLUME_RUNTIME] Session listener unavailable", exc_info=True)

    def _stop_session_listener(self) -> None:
        listener, self._session_listener = self._session_listener, None
        if listener is not None:
            try:
                listener.close()
            except Exception:
                logger.debug("[MEDIA_VOLUME_RUNTIME] Session listener retirement failed", exc_info=True)

    def _on_session_volume(self, level: float, muted: bool) -> None:
        """GUI-apartment projection of one real session notification."""
        if self._retired or not self._running or not self._supported:
            return
        # An external notification must never write back to Core Audio.
        # Keep an active user's still-debounced slider adjustment authoritative.
        if self._pending_volume is not None:
            return
        bounded = max(0.0, min(1.0, float(level)))
        if abs(bounded - self._level) <= 0.000001:
            return
        self._read_request_id += 1  # Fence older worker-read completions.
        self._read_in_flight_request = 0
        self._level = bounded
        self._publish(source="session_event")

    def _on_session_disconnected(self) -> None:
        self._stop_session_listener()
        # No periodic rebinding. The next explicit media-source admission can
        # resolve a newly created session, on its own source epoch.
        self._invalidate_pending_work()

    def _publish(self, *, source: str, notify: bool = True) -> None:
        self._revision += 1
        self._source = source
        if not notify:
            return
        snapshot = self.current_snapshot()
        for lease in list(self._active_leases):
            lease._deliver_snapshot(snapshot)


class MediaVolumeRuntimeService(RuntimeLease[_SharedMediaVolumeRuntimeOwner]):
    """Per-display lease/projection to the shared app-volume owner."""

    owner_type = _SharedMediaVolumeRuntimeOwner
    consumer_probe = "is_media_volume_consumer_alive"
    consumer_sink = "on_media_volume_runtime_snapshot"

    def __init__(
        self,
        *,
        provider: str = "spotify",
        controller_factory: VolumeControllerFactory = _create_volume_controller,
        runtime_generation: Any = None,
    ) -> None:
        super().__init__(runtime_generation=runtime_generation)
        self._configured_provider = preserve_provider_setting(provider)
        self._controller_factory = controller_factory

    def _make_owner(self) -> _SharedMediaVolumeRuntimeOwner:
        return _SharedMediaVolumeRuntimeOwner(
            provider=self._configured_provider,
            thread_manager=self._thread_manager,
            runtime_generation=self._runtime_generation,
            controller_factory=self._controller_factory,
        )

    @property
    def configured_provider(self) -> str:
        return self._configured_provider

    def set_provider_runtime(self, provider: object) -> bool:
        owner = self._owner
        if owner is None:
            normalized = preserve_provider_setting(provider)
            changed = normalized != self._configured_provider
            self._configured_provider = normalized
            return changed
        changed = owner.set_provider(provider)
        self._configured_provider = owner.provider
        return changed

    def set_runtime_volume_source(
        self, provider: object, source_app_user_model_id: object
    ) -> bool:
        owner = self._owner
        return bool(
            owner is not None
            and owner.set_runtime_source(provider, source_app_user_model_id)
        )

    def request_sync(self, *, force: bool = False) -> bool:
        owner = self._owner
        return bool(owner is not None and owner.request_sync(force=force))

    def set_volume_optimistic(self, level: float) -> bool:
        owner = self._owner
        return bool(owner is not None and owner.set_volume_optimistic(level))


def shared_media_volume_owner_count() -> int:
    """The living app-volume owners, for cardinality tests."""

    return len(_SharedMediaVolumeRuntimeOwner.owners)


def reset_shared_media_volume_runtime_for_tests() -> None:
    """Retire every shared app-volume owner (test isolation only)."""

    _SharedMediaVolumeRuntimeOwner.owners.retire_all_for_tests()
