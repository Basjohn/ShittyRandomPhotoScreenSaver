"""Event-owned shared System Stats sampler leases for the retained card.

One runtime-generation owner samples only while a retained consumer lease is
active; each display receives the same immutable snapshot: CPU, memory, uptime, aggregate network and the GPU.

The GPU is read through the graphics driver's own library, on the same pulse and worker (Windows' counters were refused:
363 ms to set up and a query error). Its library is opened only once a card has begun to show, which is after the first
picture (``_SharedSystemStatsOwner.card_shown``), and given back with the last lease.
"""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Callable
import weakref

from core.system_stats.source import CpuRamSample, WholeSystemCpuRamSource
from core.threading.manager import TaskPriority, ThreadManager, ThreadPoolType
from widgets.runtime_lease import RuntimeLease, SharedOwners, SharedRuntimeOwner


DEFAULT_SAMPLE_INTERVAL_SECONDS = 10
MIN_SAMPLE_INTERVAL_SECONDS = 10
MAX_SAMPLE_INTERVAL_SECONDS = 3_600
SAMPLE_INTERVAL_MS = DEFAULT_SAMPLE_INTERVAL_SECONDS * 1_000
#: A rate (CPU, network) needs two readings: the second one after a start comes this soon, and only that one.
SECOND_SAMPLE_MS = 1_000


def normalize_sample_interval_ms(value: Any) -> int:
    """Clamp the one shared System Stats cadence to the product-safe range."""

    try:
        seconds = int(value)
    except (TypeError, ValueError):
        seconds = DEFAULT_SAMPLE_INTERVAL_SECONDS
    seconds = max(MIN_SAMPLE_INTERVAL_SECONDS, min(MAX_SAMPLE_INTERVAL_SECONDS, seconds))
    return seconds * 1_000


@dataclass(frozen=True)
class SystemStatsRuntimeSnapshot:
    revision: int
    accepted_monotonic: float
    sample: CpuRamSample


SystemStatsSourceFactory = Callable[[], WholeSystemCpuRamSource]
OneShotScheduler = Callable[[int, Callable[[], None]], None]
TaskSubmitter = Callable[[Callable[[], Any], Callable[[Any], None], str], str]
UiDispatcher = Callable[[Callable[[], None]], bool | None]


def _default_schedule(delay_ms: int, callback: Callable[[], None]) -> None:
    ThreadManager.single_shot(delay_ms, callback)


def _default_submit(
    thread_manager: Any,
) -> TaskSubmitter:
    def submit(
        work: Callable[[], Any], complete: Callable[[Any], None], task_id: str
    ) -> str:
        return thread_manager.submit_task(
            ThreadPoolType.IO,
            work,
            task_id=task_id,
            priority=TaskPriority.LOW,
            category="system_stats.sample",
            callback=complete,
        )

    return submit


def _default_ui_dispatch(callback: Callable[[], None]) -> bool:
    return ThreadManager.run_on_ui_thread(callback)


class _SharedSystemStatsOwner(SharedRuntimeOwner):
    """One runtime-generation sampling authority, shared by display leases."""

    name = "System Stats"
    owners: SharedOwners[_SharedSystemStatsOwner] = SharedOwners()

    def __init__(
        self,
        *,
        thread_manager: Any,
        runtime_generation: Any,
        source_factory: SystemStatsSourceFactory,
        schedule: OneShotScheduler,
        submit: TaskSubmitter,
        ui_dispatch: UiDispatcher,
        sample_interval_ms: int,
    ) -> None:
        super().__init__(thread_manager=thread_manager, runtime_generation=runtime_generation)
        self._source_factory = source_factory
        self._schedule = schedule
        self._submit = submit
        self._ui_dispatch = ui_dispatch
        self._sample_interval_ms = max(
            MIN_SAMPLE_INTERVAL_SECONDS * 1_000,
            min(MAX_SAMPLE_INTERVAL_SECONDS * 1_000, int(sample_interval_ms)),
        )
        self._source: WholeSystemCpuRamSource | None = None
        self._snapshot: SystemStatsRuntimeSnapshot | None = None
        self._in_flight = False
        self._scheduled = False
        self._owner_generation = 0
        self._token = 0
        self._revision = 0
        self._sequence = 0
        self._skipped_edges = 0
        self._card_shown = False
        self._sample_soon = False
        #: A rate that is still warming gets its second reading soon: whether that one is owed, and whether it is the
        #: one-shot now pending.
        self._second_owed = False
        self._second_pending = False

    def current_snapshot(self) -> SystemStatsRuntimeSnapshot | None:
        return self._snapshot

    @property
    def skipped_edges(self) -> int:
        return self._skipped_edges

    def cardinality(self) -> dict[str, int | bool]:
        return {
            "attached_leases": self.attached_consumer_count(),
            "active_leases": self.active_consumer_count(),
            "source_live": self._source is not None,
            "in_flight": self._in_flight,
            "scheduled": self._scheduled,
        }

    def attach(self, lease: "SystemStatsRuntimeService") -> None:
        if lease.sample_interval_ms != self._sample_interval_ms:
            raise RuntimeError("shared System Stats leases require one sample interval")
        super().attach(lease)

    def activate(self, lease: "SystemStatsRuntimeService") -> bool:
        if self._retired or lease not in self._leases:
            return False
        self._active_leases.add(lease)
        if not self._running:
            try:
                self._source = self._source_factory()
            except Exception:
                self._source = None
                self._active_leases.discard(lease)
                return False
            if self._source is None:
                self._active_leases.discard(lease)
                return False
            self._running = True
            self._owner_generation += 1
            self._token += 1
            self._sample_soon = False
            self._second_owed, self._second_pending = True, False
            if self._card_shown:
                self._admit_gpu()
            self._schedule_sample(0)
        snapshot = self._snapshot
        if snapshot is not None:
            lease._deliver_snapshot(snapshot)
        return True

    def _admit_gpu(self) -> bool:
        """Whether the next sample brings a GPU figure for the first time."""
        admit = getattr(self._source, "admit_gpu", None)
        return bool(admit()) if callable(admit) else False

    def card_shown(self) -> None:
        """A card of this generation begins to fade in: the first picture is up, so the GPU may be read.

        That reading is taken now and not at the next pulse, once per generation, so the card fades in with its GPU row
        and does not grow by one ten seconds later.
        """
        if self._card_shown or self._retired:
            return
        self._card_shown = True
        if not self._running:
            return
        if not self._admit_gpu():
            return
        if self._in_flight:
            self._sample_soon = True
            return
        self._token += 1                # the pending one-shot stands down, and what it was for stays owed
        self._scheduled = False
        self._second_owed, self._second_pending = self._second_owed or self._second_pending, False
        self._schedule_sample(0)

    def deactivate(self, lease: "SystemStatsRuntimeService") -> None:
        self._active_leases.discard(lease)
        if self._active_leases or not self._running:
            return
        self._running = False
        self._owner_generation += 1
        self._token += 1
        self._in_flight = False
        # Existing one-shot callbacks remain harmlessly token-fenced, but no
        # longer count as this owner's live cadence after the final release.
        self._scheduled = False
        self._close_and_clear_source()
        # A future lease must warm a new source instead of replaying a value
        # captured by a prior consumer lifetime. Keep ``_revision`` monotonic
        # so an old completion can never look newer than fresh state.
        self._snapshot = None

    def retire(self) -> None:
        if self._retired:
            return
        self._running = False
        self._retired = True
        self._owner_generation += 1
        self._token += 1
        self._in_flight = False
        self._scheduled = False
        self._active_leases.clear()
        self._leases.clear()
        self._close_and_clear_source()
        self._snapshot = None
        self._thread_manager = None
        self.owners.drop(self)

    def _close_and_clear_source(self) -> None:
        source, self._source = self._source, None
        close = getattr(source, "close", None)
        if not callable(close):
            return

        def give_back() -> None:
            try:
                close()
            except Exception:
                pass

        # Giving a driver's library back can take the driver a while: not on the GUI thread, unless no worker takes it.
        holds_gpu = getattr(source, "holds_gpu", None)
        if callable(holds_gpu) and holds_gpu():
            self._sequence += 1
            try:
                self._submit(give_back, lambda _result: None, f"system_stats_close_{id(self)}_{self._sequence}")
                return
            except Exception:
                pass
        give_back()

    def _schedule_sample(self, delay_ms: int) -> None:
        if self._retired or not self._running or self._scheduled:
            return
        owner_generation = self._owner_generation
        token = self._token
        self._scheduled = True
        owner_ref = weakref.ref(self)

        def scheduled() -> None:
            owner = owner_ref()
            if owner is not None and token == owner._token:
                owner._scheduled = False
                owner._sample_edge(owner_generation, token)

        scheduled._srpss_runtime_generation = self._runtime_generation
        try:
            self._schedule(max(0, int(delay_ms)), scheduled)
        except Exception:
            self._scheduled = False
            self._running = False
            self._owner_generation += 1
            self._token += 1
            self._close_and_clear_source()

    def _sample_edge(self, owner_generation: int, token: int) -> None:
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or token != self._token
        ):
            return
        if self._in_flight:
            self._skipped_edges += 1
            return
        source = self._source
        if source is None:
            return
        self._in_flight = True
        self._sequence += 1
        sequence = self._sequence

        def work() -> CpuRamSample:
            return source.sample()

        work._srpss_runtime_generation = self._runtime_generation

        def complete(result: Any) -> None:
            def deliver() -> None:
                self._complete_sample(result, owner_generation, token)

            deliver._srpss_runtime_generation = self._runtime_generation
            try:
                dispatched = self._ui_dispatch(deliver)
            except Exception:
                dispatched = False
            if dispatched is False:
                self._fail_closed_ui_dispatch(owner_generation, token)

        complete._srpss_runtime_generation = self._runtime_generation

        try:
            self._submit(
                work,
                complete,
                f"system_stats_sample_{id(self)}_{owner_generation}_{sequence}",
            )
        except Exception:
            self._in_flight = False
            if (
                self._running
                and owner_generation == self._owner_generation
                and token == self._token
            ):
                self._schedule_sample(self._sample_interval_ms)

    def _fail_closed_ui_dispatch(self, owner_generation: int, token: int) -> None:
        """Stop rather than strand a live sampler when UI delivery is rejected.

        Completion normally transitions state on the UI thread. If that queue
        rejects the delivery, scheduling another worker pulse would create work
        with no legal publication path. Fence the worker result and release the
        source instead; a later normal recreation can establish a fresh owner.
        """

        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or token != self._token
        ):
            return
        self._in_flight = False
        self._running = False
        self._owner_generation += 1
        self._token += 1
        self._scheduled = False
        self._close_and_clear_source()
        self._snapshot = None
        self.end_active_leases()

    def _complete_sample(self, result: Any, owner_generation: int, token: int) -> None:
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or token != self._token
        ):
            return
        self._in_flight = False
        soon, self._sample_soon = self._sample_soon, False
        next_delay_ms = 0 if soon else self._sample_interval_ms
        self._second_pending = False
        if self._second_owed and not soon:
            self._second_owed = False
            sample = getattr(result, "result", None)
            if "warming" in (getattr(sample, "cpu_status", None), getattr(sample, "network_status", None)):
                next_delay_ms, self._second_pending = SECOND_SAMPLE_MS, True
        if not bool(getattr(result, "success", False)) or not isinstance(
            getattr(result, "result", None), CpuRamSample
        ):
            self._schedule_sample(next_delay_ms)
            return
        self._revision += 1
        self._snapshot = SystemStatsRuntimeSnapshot(
            revision=self._revision,
            accepted_monotonic=time.monotonic(),
            sample=result.result,
        )
        for lease in list(self._active_leases):
            lease._deliver_snapshot(self._snapshot)
        # Fixed delay is measured from completion, so there is never a queued
        # telemetry pulse competing with an already-running collection.
        self._schedule_sample(next_delay_ms)


class SystemStatsRuntimeService(RuntimeLease[_SharedSystemStatsOwner]):
    """Per-display consumer lease for one shared runtime-generation owner."""

    owner_type = _SharedSystemStatsOwner
    consumer_probe = "is_system_stats_consumer_alive"
    consumer_sink = "on_system_stats_runtime_snapshot"

    def __init__(
        self,
        *,
        runtime_generation: Any = None,
        source_factory: SystemStatsSourceFactory = WholeSystemCpuRamSource,
        schedule: OneShotScheduler = _default_schedule,
        submit_factory: Callable[[Any], TaskSubmitter] = _default_submit,
        ui_dispatch: UiDispatcher = _default_ui_dispatch,
        sample_interval_seconds: Any = DEFAULT_SAMPLE_INTERVAL_SECONDS,
    ) -> None:
        super().__init__(runtime_generation=runtime_generation)
        self._source_factory = source_factory
        self._schedule = schedule
        self._submit_factory = submit_factory
        self._ui_dispatch = ui_dispatch
        self._sample_interval_ms = normalize_sample_interval_ms(sample_interval_seconds)

    def _make_owner(self) -> _SharedSystemStatsOwner:
        return _SharedSystemStatsOwner(
            thread_manager=self._thread_manager,
            runtime_generation=self._runtime_generation,
            source_factory=self._source_factory,
            schedule=self._schedule,
            submit=self._submit_factory(self._thread_manager),
            ui_dispatch=self._ui_dispatch,
            sample_interval_ms=self._sample_interval_ms,
        )

    @property
    def sample_interval_ms(self) -> int:
        return self._sample_interval_ms

    def card_shown(self) -> None:
        """This lease's card begins to show (``_SharedSystemStatsOwner.card_shown``)."""
        if self._owner is not None:
            self._owner.card_shown()


def shared_system_stats_owner_count() -> int:
    """The living System Stats owners, for cardinality tests."""

    return len(_SharedSystemStatsOwner.owners)


def reset_shared_system_stats_runtime_for_tests() -> None:
    """Retire every shared System Stats owner (test isolation only)."""

    _SharedSystemStatsOwner.owners.retire_all_for_tests()
