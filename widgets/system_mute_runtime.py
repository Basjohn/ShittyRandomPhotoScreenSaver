"""Event-driven, shared Core Audio ownership for Media and future OSD.

One Core Audio callback session serves the admitted Media generation leases on
the GUI/COM apartment. Runtime generations retain independent publication
fences, but concurrent display generations do not create a second endpoint.
Inactive presentation has no endpoint registration or 30-second poll.
"""
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Callable

from core.logging.logger import get_logger
from core.media.audio_event_session import AudioEventState
from widgets.runtime_lease import RuntimeLease, SharedOwners, SharedRuntimeOwner

logger = get_logger(__name__)


@dataclass(frozen=True)
class SystemMuteRuntimeSnapshot:
    """One coherent system-mute revision delivered to active presenters."""

    revision: int
    available: bool
    muted: bool
    source: str
    volume: float | None = None
    endpoint_token: int = 0


SystemMuteBackendFactory = Callable[[], Any]


def _load_system_mute_backend() -> Any:
    # This import creates no endpoint or callback; registration belongs only
    # to an active Media/OSD owner through the retained shared session.
    from core.media.audio_shared_source import SharedCoreAudioBackend

    return SharedCoreAudioBackend()


class _SharedSystemMuteRuntimeOwner(SharedRuntimeOwner):
    """Runtime-generation publication owner; endpoint is a shared event source."""

    name = "system mute"
    owners: SharedOwners[_SharedSystemMuteRuntimeOwner] = SharedOwners()

    _EXTERNAL_REFRESH_THROTTLE_SEC = 0.1

    def __init__(
        self,
        *,
        thread_manager: Any,
        runtime_generation: Any,
        backend_factory: SystemMuteBackendFactory = _load_system_mute_backend,
    ) -> None:
        super().__init__(thread_manager=thread_manager, runtime_generation=runtime_generation)
        try:
            self._backend = backend_factory()
        except Exception:
            logger.error("[SYSTEM_AUDIO] Backend construction failed closed", exc_info=True)
            self._backend = None
        self._owner_generation = 0
        self._last_refresh_ts = 0.0
        self._available = False
        self._muted = False
        self._volume: float | None = None
        self._endpoint_token = 0
        self._source_revision = -1
        self._revision = 1
        self._source = "initial"

    @property
    def owner_generation(self) -> int:
        return self._owner_generation

    @property
    def backend(self) -> Any:
        return self._backend

    def current_snapshot(self) -> SystemMuteRuntimeSnapshot:
        return SystemMuteRuntimeSnapshot(
            revision=self._revision,
            available=self._available,
            muted=self._muted,
            source=self._source,
            volume=self._volume,
            endpoint_token=self._endpoint_token,
        )

    def activate(self, lease: "SystemMuteRuntimeService") -> bool:
        if self._retired or lease not in self._leases:
            return False
        self._active_leases.add(lease)
        if not self._running:
            from core.media.media_native_trace import trace_media_native_stage
            trace_media_native_stage(
                component="mute_button",
                stage="owner_activate_begin",
                generation=self._runtime_generation,
                detail="event_driven=true",
            )
            self._running = True
            self._owner_generation += 1
            backend = self._backend
            try:
                started = bool(backend is not None and backend.start(self._on_event_state))
            except Exception:
                logger.error("[SYSTEM_AUDIO] Event subscription failed closed", exc_info=True)
                started = False
            if not started:
                self._running = False
                self._owner_generation += 1
                self._active_leases.discard(lease)
                return False
            trace_media_native_stage(
                component="mute_button",
                stage="owner_activate_complete",
                generation=self._runtime_generation,
                detail="event_driven=true",
            )
        lease._deliver_snapshot(self.current_snapshot())
        return True

    def deactivate(self, lease: "SystemMuteRuntimeService") -> None:
        self._active_leases.discard(lease)
        if list(self._active_leases) or not self._running:
            return
        self._running = False
        self._owner_generation += 1
        backend = self._backend
        if backend is not None:
            backend.stop()
        self._available = False
        self._muted = False
        self._volume = None
        self._endpoint_token = 0
        self._source_revision = -1
        self._source = "inactive"

    def _on_event_state(self, state: AudioEventState) -> None:
        if self._retired or not self._running:
            return
        if (state.endpoint_token < self._endpoint_token or
                (state.endpoint_token == self._endpoint_token and
                 state.revision <= self._source_revision)):
            return
        self._source_revision = state.revision
        available = bool(state.available)
        muted = bool(state.muted) if available else False
        volume = float(state.volume) if available and state.volume is not None else None
        next_values = (available, muted, volume, state.endpoint_token)
        current_values = (self._available, self._muted, self._volume, self._endpoint_token)
        if next_values == current_values:
            return
        self._available, self._muted, self._volume, self._endpoint_token = next_values
        self._publish(source=state.source)

    def request_refresh(self, *, force: bool = False, source: str = "refresh") -> bool:
        """One explicit input-triggered read, never a recurring reconciliation poll."""
        if self._retired or not self._running:
            return False
        now = time.monotonic()
        if not force and now - self._last_refresh_ts < self._EXTERNAL_REFRESH_THROTTLE_SEC:
            return False
        self._last_refresh_ts = now
        backend = self._backend
        try:
            return bool(backend is not None and backend.request_snapshot())
        except Exception:
            logger.debug("[SYSTEM_AUDIO] Explicit snapshot failed", exc_info=True)
            return False

    def toggle_mute(self) -> bool:
        if self._retired or not self._running or not self._available:
            return False
        backend = self._backend
        try:
            result = backend.toggle_mute() if backend is not None else None
        except Exception:
            logger.debug("[SYSTEM_AUDIO] Toggle failed", exc_info=True)
            result = None
        # Preserve the admitted-click feedback contract even if a device was
        # unplugged between the displayed state and the user interaction.
        if isinstance(result, bool) and result != self._muted:
            self._muted = result
            self._publish(source="toggle")
        return True

    def step_system_volume(self, delta: float) -> float | None:
        if self._retired or not self._running or not self._available:
            return None
        backend = self._backend
        try:
            result = backend.step_volume(float(delta)) if backend is not None else None
        except Exception:
            logger.debug("[SYSTEM_AUDIO] Volume step failed", exc_info=True)
            return None
        if not isinstance(result, (int, float)) or isinstance(result, bool):
            return None
        # The event source handles the callback echo and latest-value
        # publication. A step must never query a second endpoint or poll.
        return float(result)

    def retire(self) -> None:
        if self._retired:
            return
        was_running = self._running
        self._retired = True
        self._running = False
        self._owner_generation += 1
        self._active_leases.clear()
        self._leases.clear()
        backend, self._backend = self._backend, None
        try:
            if was_running and backend is not None:
                backend.stop()
        finally:
            self._thread_manager = None
            self.owners.drop(self)

    def _publish(self, *, source: str) -> None:
        self._revision += 1
        self._source = source
        snapshot = self.current_snapshot()
        for lease in list(self._active_leases):
            lease._deliver_snapshot(snapshot)


class SystemMuteRuntimeService(RuntimeLease[_SharedSystemMuteRuntimeOwner]):
    """Per-display lease/projection to the shared system-mute owner."""

    owner_type = _SharedSystemMuteRuntimeOwner
    consumer_probe = "is_system_mute_consumer_alive"
    consumer_sink = "on_system_mute_runtime_snapshot"

    def __init__(
        self,
        *,
        backend_factory: SystemMuteBackendFactory = _load_system_mute_backend,
        runtime_generation: Any = None,
    ) -> None:
        super().__init__(runtime_generation=runtime_generation)
        self._backend_factory = backend_factory

    def _make_owner(self) -> _SharedSystemMuteRuntimeOwner:
        return _SharedSystemMuteRuntimeOwner(
            thread_manager=self._thread_manager,
            runtime_generation=self._runtime_generation,
            backend_factory=self._backend_factory,
        )

    def request_refresh(self, *, force: bool = False, source: str = "refresh") -> bool:
        owner = self._owner
        return bool(
            owner is not None and owner.request_refresh(force=force, source=source)
        )

    def toggle_mute(self) -> bool:
        owner = self._owner
        return bool(owner is not None and owner.toggle_mute())

    def step_system_volume(self, delta: float) -> float | None:
        owner = self._owner
        return owner.step_system_volume(delta) if owner is not None else None


def shared_system_mute_owner_count() -> int:
    """Return the live shared-owner count for focused cardinality tests."""

    return len(_SharedSystemMuteRuntimeOwner.owners)


def reset_shared_system_mute_runtime_for_tests() -> None:
    """Retire all process-shared mute owners (test isolation only)."""

    _SharedSystemMuteRuntimeOwner.owners.retire_all_for_tests()
