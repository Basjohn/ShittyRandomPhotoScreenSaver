"""Shared, lease-based runtime ownership for the Friend Pulse source state.

The owner is deliberately presentation-neutral: it owns cache/source work and
one immutable accepted snapshot per runtime generation.  Per-display leases
only project that state for their own privacy policy and never start a second
Steam request cadence.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import weakref
from typing import Any, Callable

from core.settings.default_contract import require_canonical_default
from core.settings.storage_paths import get_steam_cache_dir
from core.steam.assets import SteamAssetRecord, fetch_steam_avatar
from core.steam.credentials import (
    derive_profile_cache_key,
    load_credentials,
    read_credential_metadata,
)
from core.steam.friend_pulse import (
    FriendPulseProjection,
    FriendPulseSnapshot,
    project_friend_pulse,
)
from core.steam.friend_pulse_pins import (
    load_friend_pulse_pins,
    save_friend_pulse_pins,
)
from core.steam.models import SteamResultStatus
from core.steam.friend_pulse_cache import (
    load_friend_pulse_cache_snapshot,
    refresh_friend_pulse_cache,
)
from core.threading.manager import TaskPriority, ThreadManager
from widgets.runtime_lease import RuntimeLease, SharedOwners, SharedRuntimeOwner


_DEFAULT_REFRESH_MINUTES = int(require_canonical_default("widgets.steam.refresh_minutes"))
_DEFAULT_PRIVACY_MODE = str(require_canonical_default("widgets.steam.privacy_mode"))
_DEFAULT_VISIBLE_CAPACITY = int(
    require_canonical_default("widgets.friend_pulse.visible_row_capacity")
)


@dataclass(frozen=True)
class FriendPulseRuntimeConfig:
    refresh_minutes: int = _DEFAULT_REFRESH_MINUTES
    privacy_mode: str = _DEFAULT_PRIVACY_MODE
    capacity: int = _DEFAULT_VISIBLE_CAPACITY

    def normalized(self) -> "FriendPulseRuntimeConfig":
        try:
            refresh = int(self.refresh_minutes)
        except (TypeError, ValueError):
            refresh = _DEFAULT_REFRESH_MINUTES
        try:
            capacity = int(self.capacity)
        except (TypeError, ValueError):
            capacity = _DEFAULT_VISIBLE_CAPACITY
        mode = str(self.privacy_mode or _DEFAULT_PRIVACY_MODE).strip().title()
        return replace(
            self,
            refresh_minutes=max(5, min(240, refresh)),
            capacity=max(1, min(24, capacity)),
            privacy_mode=(
                mode
                if mode in {"Strict", "Balanced", "Rich"}
                else _DEFAULT_PRIVACY_MODE
            ),
        )


@dataclass(frozen=True)
class _FriendPulseWorkResult:
    snapshot: FriendPulseSnapshot
    pins: frozenset[str] | None = None


class _SharedFriendPulseOwner(SharedRuntimeOwner):
    """One runtime generation's friend list, pins and avatars."""

    name = "Friend Pulse"
    owners: SharedOwners[_SharedFriendPulseOwner] = SharedOwners()

    def __init__(
        self,
        *,
        config: FriendPulseRuntimeConfig,
        thread_manager: Any,
        runtime_generation: Any,
        cache_loader: Callable = load_friend_pulse_cache_snapshot,
        refresh_loader: Callable = refresh_friend_pulse_cache,
        credentials_loader: Callable = load_credentials,
        metadata_loader: Callable = read_credential_metadata,
        ui_dispatch: Callable = ThreadManager.run_on_ui_thread,
        scheduler: Callable = ThreadManager.single_shot,
        avatar_fetcher: Callable = fetch_steam_avatar,
        avatar_cache_dir_resolver: Callable[[str], Path] | None = None,
        pin_loader: Callable = load_friend_pulse_pins,
        pin_saver: Callable = save_friend_pulse_pins,
    ) -> None:
        super().__init__(thread_manager=thread_manager, runtime_generation=runtime_generation)
        self._config = config.normalized()
        self._cache_loader, self._refresh_loader = cache_loader, refresh_loader
        self._credentials_loader, self._metadata_loader = (
            credentials_loader,
            metadata_loader,
        )
        self._ui_dispatch, self._scheduler = ui_dispatch, scheduler
        self._avatar_fetcher = avatar_fetcher
        self._pin_loader = pin_loader
        self._pin_saver = pin_saver
        self._avatar_cache_dir_resolver = avatar_cache_dir_resolver or (
            lambda profile_key: get_steam_cache_dir(profile_key=profile_key)
            / "friend_pulse_avatars"
        )
        self._owner_generation = self._request_id = self._schedule_token = 0
        self._due_cancel: Callable[[], object] | None = None
        self._in_flight = False
        self._snapshot: FriendPulseSnapshot | None = None
        self._snapshot_revision = self._avatar_epoch = 0
        self._avatar_in_flight = False
        self._avatar_request_id = 0
        self._avatar_sources: dict[str, str] = {}
        self._avatar_source_urls: dict[str, str] = {}
        self._friend_steam_ids: dict[str, str] = {}
        self._profile_key: str | None = None
        self._pinned_fingerprints: frozenset[str] = frozenset()

    @property
    def owner_generation(self) -> int:
        return self._owner_generation

    def current_snapshot(self) -> FriendPulseSnapshot | None:
        return self._snapshot

    def attach(self, lease: "FriendPulseRuntimeService") -> None:
        super().attach(lease)
        self.configure_refresh_minutes(lease.config.refresh_minutes)

    def configure_refresh_minutes(self, refresh_minutes: int) -> None:
        """Apply the one canonical Steam cadence to this shared owner."""

        normalized = (
            FriendPulseRuntimeConfig(refresh_minutes=refresh_minutes)
            .normalized()
            .refresh_minutes
        )
        if normalized == self._config.refresh_minutes:
            return
        self._config = replace(self._config, refresh_minutes=normalized)
        if not self._running:
            return
        # Invalidate an already queued deadline.  An in-flight completion will
        # schedule from its completion edge using the new interval; otherwise
        # establish the replacement deadline now.
        self._schedule_token += 1
        self._cancel_due()
        if not self._in_flight:
            self._schedule_next()

    def activate(self, lease: "FriendPulseRuntimeService") -> bool:
        if self._retired or lease not in self._leases or self._thread_manager is None:
            return False
        self._active_leases.add(lease)
        if self._running:
            if self._snapshot is not None:
                lease._deliver_snapshot(self._snapshot)
                self.request_avatar_hydration()
            return True
        self._running = True
        self._owner_generation += 1
        self._schedule_token += 1
        self._submit_cache_load()
        return True

    def deactivate(self, lease: "FriendPulseRuntimeService") -> None:
        self._active_leases.discard(lease)
        if self._active_leases or not self._running:
            return
        self._running = False
        self._owner_generation += 1
        self._schedule_token += 1
        self._cancel_due()
        self._in_flight = False
        self._avatar_in_flight = False
        self._avatar_request_id += 1
        self._avatar_epoch += 1
        self._snapshot = None  # comparison history/state dies with the last lease
        self._avatar_sources.clear()
        self._avatar_source_urls.clear()
        self._friend_steam_ids.clear()
        self._pinned_fingerprints = frozenset()

    def retire(self) -> None:
        if self._retired:
            return
        self._running = False
        self._retired = True
        self._owner_generation += 1
        self._schedule_token += 1
        self._cancel_due()
        self._in_flight = False
        self._avatar_in_flight = False
        self._avatar_request_id += 1
        self._avatar_epoch += 1
        self._snapshot = None
        self._avatar_sources.clear()
        self._avatar_source_urls.clear()
        self._friend_steam_ids.clear()
        self._pinned_fingerprints = frozenset()
        self._active_leases.clear()
        self._leases.clear()
        self.owners.drop(self)

    def refresh(self) -> bool:
        if self._retired or not self._running or self._in_flight:
            return False
        self._submit_refresh()
        return True

    def _submit_cache_load(self) -> None:
        self._submit_work("friend_pulse_cache_load", self._cache_worker)

    def _submit_refresh(self) -> None:
        self._submit_work("friend_pulse_refresh", self._refresh_worker)

    def _submit_work(self, category: str, worker: Callable[[], Any]) -> None:
        if self._retired or not self._running or self._in_flight:
            return
        self._in_flight = True
        self._request_id += 1
        request_id, owner_generation = self._request_id, self._owner_generation

        def completed(result: Any) -> None:
            work_result = (
                getattr(result, "result", None)
                if getattr(result, "success", False)
                else None
            )

            def deliver() -> None:
                self._complete(
                    owner_generation,
                    request_id,
                    work_result,
                    completed_refresh=(category == "friend_pulse_refresh"),
                )

            deliver._srpss_runtime_generation = self._runtime_generation
            try:
                dispatched = self._ui_dispatch(deliver)
            except Exception:
                dispatched = False
            if dispatched is False:
                self._fail_closed_ui_dispatch(
                    owner_generation,
                    request_id=request_id,
                )

        # Bound methods cannot carry runtime metadata themselves.  Keep the
        # worker closure generation-tagged so ThreadManager can reject it once
        # the owning Quick generation has retired.
        def tagged_worker() -> Any:
            return worker()

        tagged_worker._srpss_runtime_generation = self._runtime_generation
        completed._srpss_runtime_generation = self._runtime_generation
        try:
            self._thread_manager.submit_io_task(
                tagged_worker,
                callback=completed,
                category=category,
                priority=TaskPriority.LOW,
            )
        except Exception:
            self._complete(
                owner_generation,
                request_id,
                None,
                completed_refresh=(category == "friend_pulse_refresh"),
            )

    def _cache_worker(self) -> _FriendPulseWorkResult:
        metadata = self._metadata_loader()
        if metadata is None:
            return _FriendPulseWorkResult(
                FriendPulseSnapshot(status=SteamResultStatus.NOT_CONFIGURED)
            )
        self._profile_key = metadata.profile_cache_key
        try:
            pins = frozenset(self._pin_loader(metadata.profile_cache_key))
        except Exception:
            pins = frozenset()
        return _FriendPulseWorkResult(
            self._cache_loader(profile_key=metadata.profile_cache_key, previous=None),
            pins=pins,
        )

    def _refresh_worker(self) -> _FriendPulseWorkResult:
        credential = self._credentials_loader()
        if credential is None:
            return _FriendPulseWorkResult(
                FriendPulseSnapshot(status=SteamResultStatus.NOT_CONFIGURED)
            )
        profile_identifier = getattr(credential, "profile_identifier", None)
        if isinstance(profile_identifier, str) and profile_identifier.strip():
            self._profile_key = derive_profile_cache_key(profile_identifier)
        snapshot = self._refresh_loader(
            credential=credential,
            previous=self._snapshot,
            force=True,
        )
        return _FriendPulseWorkResult(snapshot=snapshot)

    def _complete(
        self,
        owner_generation: int,
        request_id: int,
        work_result: object | None,
        *,
        completed_refresh: bool,
    ) -> None:
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or request_id != self._request_id
        ):
            return
        self._in_flight = False
        snapshot: FriendPulseSnapshot | None
        pins: frozenset[str] | None = None
        if isinstance(work_result, _FriendPulseWorkResult):
            snapshot = work_result.snapshot
            pins = work_result.pins
        elif isinstance(work_result, FriendPulseSnapshot):
            # Compatibility seam for focused tests/custom loaders.
            snapshot = work_result
        else:
            snapshot = None
        pins_changed = False
        if pins is not None and pins != self._pinned_fingerprints:
            self._pinned_fingerprints = frozenset(pins)
            pins_changed = True
        action_targets_changed = False
        if snapshot is not None:
            friend_steam_ids = {
                entry.identity_fingerprint: entry.steam_id
                for entry in snapshot.entries
                if entry.steam_id
            }
            snapshot = replace(
                snapshot,
                entries=tuple(
                    replace(entry, steam_id=None) for entry in snapshot.entries
                ),
            )
            action_targets_changed = friend_steam_ids != self._friend_steam_ids
            self._friend_steam_ids = friend_steam_ids
        snapshot_changed = snapshot is not None and snapshot != self._snapshot
        if snapshot is not None and (
            snapshot_changed or action_targets_changed or pins_changed
        ):
            if snapshot_changed:
                accepted_avatar_urls = {
                    entry.identity_fingerprint: entry.avatar_url
                    for entry in snapshot.entries
                    if entry.avatar_url
                }
                self._avatar_sources = {
                    fingerprint: source
                    for fingerprint, source in self._avatar_sources.items()
                    if self._avatar_source_urls.get(fingerprint)
                    == accepted_avatar_urls.get(fingerprint)
                }
                self._avatar_source_urls = {
                    fingerprint: accepted_avatar_urls[fingerprint]
                    for fingerprint in self._avatar_sources
                }
                self._snapshot = snapshot
                self._snapshot_revision += 1
                self._avatar_epoch += 1
            for lease in tuple(self._active_leases):
                lease._deliver_snapshot(snapshot)
            if snapshot_changed:
                self.request_avatar_hydration()
        elif pins_changed and self._snapshot is not None:
            for lease in tuple(self._active_leases):
                lease._deliver_snapshot(self._snapshot)
        if completed_refresh:
            self._schedule_next()
        elif self._running:
            # Cache-first startup is an immediate display opportunity, not a
            # refresh delay.  The credentialed refresh remains source-owned and
            # starts only after this cache worker has completed.
            self._submit_refresh()

    def request_avatar_hydration(self) -> None:
        """Hydrate the union of visible Rich rows once for every source state."""

        snapshot = self._snapshot
        if (
            self._retired
            or not self._running
            or snapshot is None
            or self._avatar_in_flight
            or not self._profile_key
        ):
            return
        wanted: list[tuple[str, str]] = []
        for lease in tuple(self._active_leases):
            if not lease._wants_rich_avatars():
                continue
            for entry in lease._visible_avatar_entries(snapshot):
                candidate = (entry.identity_fingerprint, entry.avatar_url)
                if (
                    entry.avatar_url
                    and entry.identity_fingerprint not in self._avatar_sources
                    and candidate not in wanted
                ):
                    wanted.append(candidate)
        if not wanted:
            return
        self._avatar_in_flight = True
        self._avatar_request_id += 1
        avatar_request_id = self._avatar_request_id
        owner_generation, revision, epoch = (
            self._owner_generation,
            self._snapshot_revision,
            self._avatar_epoch,
        )
        profile_key = self._profile_key
        requested_urls = dict(wanted)

        def worker() -> dict[str, str]:
            cache_dir = self._avatar_cache_dir_resolver(profile_key)
            resolved: dict[str, str] = {}
            for fingerprint, url in wanted:
                result = self._avatar_fetcher(cache_dir=cache_dir, url=url)
                if isinstance(result, SteamAssetRecord):
                    resolved[fingerprint] = result.path.resolve().as_uri()
            return resolved

        def completed(result: Any) -> None:
            resolved = (
                getattr(result, "result", {})
                if getattr(result, "success", False)
                else {}
            )

            def deliver() -> None:
                self._complete_avatars(
                    avatar_request_id,
                    owner_generation,
                    revision,
                    epoch,
                    resolved,
                    requested_urls,
                )

            deliver._srpss_runtime_generation = self._runtime_generation
            try:
                dispatched = self._ui_dispatch(deliver)
            except Exception:
                dispatched = False
            if dispatched is False:
                self._fail_closed_ui_dispatch(
                    owner_generation,
                    avatar_request_id=avatar_request_id,
                )

        worker._srpss_runtime_generation = self._runtime_generation
        completed._srpss_runtime_generation = self._runtime_generation
        try:
            self._thread_manager.submit_io_task(
                worker,
                callback=completed,
                category="friend_pulse_avatar_hydration",
                priority=TaskPriority.LOW,
            )
        except Exception:
            self._avatar_in_flight = False

    def _complete_avatars(
        self,
        avatar_request_id: int,
        owner_generation: int,
        revision: int,
        epoch: int,
        resolved: object,
        requested_urls: object | None = None,
    ) -> None:
        if avatar_request_id != self._avatar_request_id:
            return
        self._avatar_in_flight = False
        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
        ):
            return
        if revision != self._snapshot_revision or epoch != self._avatar_epoch:
            self.request_avatar_hydration()
            return
        if not isinstance(resolved, dict):
            return
        current_urls = {
            entry.identity_fingerprint: entry.avatar_url
            for entry in (self._snapshot.entries if self._snapshot else ())
            if entry.avatar_url
        }
        source_urls = (
            requested_urls if isinstance(requested_urls, dict) else current_urls
        )
        valid = {
            str(key): str(value)
            for key, value in resolved.items()
            if str(value).startswith("file:")
            and str(source_urls.get(str(key), "")) == current_urls.get(str(key))
        }
        changed = {
            key: value
            for key, value in valid.items()
            if self._avatar_sources.get(key) != value
            or self._avatar_source_urls.get(key) != current_urls.get(key)
        }
        if not changed:
            return
        self._avatar_sources.update(changed)
        self._avatar_source_urls.update(
            {key: current_urls[key] for key in changed if key in current_urls}
        )
        if self._snapshot is not None:
            for lease in tuple(self._active_leases):
                if lease._wants_rich_avatars():
                    lease._deliver_snapshot(self._snapshot)

    def _fail_closed_ui_dispatch(
        self,
        owner_generation: int,
        *,
        request_id: int | None = None,
        avatar_request_id: int | None = None,
    ) -> None:
        """Fence all work when the owning UI generation rejects publication."""

        if (
            self._retired
            or not self._running
            or owner_generation != self._owner_generation
            or (request_id is not None and request_id != self._request_id)
            or (
                avatar_request_id is not None
                and avatar_request_id != self._avatar_request_id
            )
        ):
            return
        self._running = False
        self._owner_generation += 1
        self._request_id += 1
        self._schedule_token += 1
        self._in_flight = False
        self._avatar_in_flight = False
        self._avatar_request_id += 1
        self._avatar_epoch += 1
        self._snapshot = None
        self._avatar_sources.clear()
        self._avatar_source_urls.clear()
        self._friend_steam_ids.clear()
        self._pinned_fingerprints = frozenset()
        self.end_active_leases()

    def _cancel_due(self) -> None:
        """Cancelled, never only fenced: a fenced deadline stays pending (a QTimer below the application holding its
        callback) until it expires, and a Settings exit that renews the widget within its generation (whose cancel edge
        never runs) left one more each time (6 Dec census)."""
        cancel, self._due_cancel = self._due_cancel, None
        if cancel is not None:
            cancel()

    def _schedule_next(self) -> None:
        if self._retired or not self._running or not self._active_leases:
            return
        self._cancel_due()
        self._schedule_token += 1
        token, generation = self._schedule_token, self._owner_generation
        owner_ref = weakref.ref(self)

        def due() -> None:
            owner = owner_ref()
            if (
                owner is None
                or owner._retired
                or not owner._running
                or token != owner._schedule_token
                or generation != owner._owner_generation
            ):
                return
            owner._due_cancel = None
            if not owner._in_flight:
                owner._submit_refresh()

        due._srpss_runtime_generation = self._runtime_generation
        handle = self._scheduler(self._config.refresh_minutes * 60_000, due)
        self._due_cancel = getattr(handle, "cancel", None)

    def avatar_view_changed(self) -> None:
        """Invalidate one visible-only hydration pass without adding cadence."""

        if self._retired or not self._running:
            return
        self._avatar_epoch += 1
        self.request_avatar_hydration()

    def toggle_pin(self, identity_fingerprint: str) -> bool:
        fingerprint = str(identity_fingerprint or "").strip()
        if (
            not fingerprint
            or fingerprint not in self._friend_steam_ids
            or not self._profile_key
        ):
            return False
        pins = set(self._pinned_fingerprints)
        if fingerprint in pins:
            pins.remove(fingerprint)
        else:
            pins.add(fingerprint)
        self._pinned_fingerprints = frozenset(pins)
        if self._snapshot is not None:
            for lease in tuple(self._active_leases):
                lease._deliver_snapshot(self._snapshot)

        profile_key = self._profile_key
        persisted = self._pinned_fingerprints

        def worker() -> None:
            self._pin_saver(profile_key, persisted)

        worker._srpss_runtime_generation = self._runtime_generation
        try:
            self._thread_manager.submit_io_task(
                worker,
                category="friend_pulse_pin_persist",
                priority=TaskPriority.LOW,
            )
        except Exception:
            # The in-memory working state remains useful for this runtime; a
            # later toggle will attempt persistence again.
            pass
        return True


class FriendPulseRuntimeService(RuntimeLease[_SharedFriendPulseOwner]):
    """Per-display lease joining one generation-scoped neutral owner."""

    owner_type = _SharedFriendPulseOwner
    consumer_probe = "is_friend_pulse_consumer_alive"

    def __init__(
        self,
        *,
        config: FriendPulseRuntimeConfig | None = None,
        runtime_generation: Any = None,
        cache_loader: Callable = load_friend_pulse_cache_snapshot,
        refresh_loader: Callable = refresh_friend_pulse_cache,
        credentials_loader: Callable = load_credentials,
        metadata_loader: Callable = read_credential_metadata,
        ui_dispatch: Callable = ThreadManager.run_on_ui_thread,
        scheduler: Callable = ThreadManager.single_shot,
        avatar_fetcher: Callable = fetch_steam_avatar,
        avatar_cache_dir_resolver: Callable[[str], Path] | None = None,
        pin_loader: Callable = load_friend_pulse_pins,
        pin_saver: Callable = save_friend_pulse_pins,
    ) -> None:
        super().__init__(runtime_generation=runtime_generation)
        self._config = (config or FriendPulseRuntimeConfig()).normalized()
        self._visible_row_indices = tuple(range(self._config.capacity))
        self._seams = {
            "cache_loader": cache_loader,
            "refresh_loader": refresh_loader,
            "credentials_loader": credentials_loader,
            "metadata_loader": metadata_loader,
            "ui_dispatch": ui_dispatch,
            "scheduler": scheduler,
            "avatar_fetcher": avatar_fetcher,
            "avatar_cache_dir_resolver": avatar_cache_dir_resolver,
            "pin_loader": pin_loader,
            "pin_saver": pin_saver,
        }

    def _make_owner(self) -> _SharedFriendPulseOwner:
        return _SharedFriendPulseOwner(
            config=self._config,
            thread_manager=self._thread_manager,
            runtime_generation=self._runtime_generation,
            **self._seams,
        )

    def refresh(self) -> bool:
        return bool(self._owner and self._owner.refresh())

    def friend_steam_id(self, identity_fingerprint: str) -> str | None:
        if not self.is_running() or self._owner is None:
            return None
        return self._owner._friend_steam_ids.get(str(identity_fingerprint or ""))

    def toggle_pin(self, identity_fingerprint: str) -> bool:
        return bool(
            self.is_running()
            and self._owner is not None
            and self._owner.toggle_pin(identity_fingerprint)
        )

    def friend_avatar_source(self, identity_fingerprint: str) -> str:
        if self._owner is None:
            return ""
        return str(self._owner._avatar_sources.get(str(identity_fingerprint or ""), ""))

    def update_visible_range(self, first_index: int, last_index: int) -> bool:
        """Publish a bounded presentation viewport to the shared avatar owner."""

        if self._retired:
            return False
        try:
            requested_first = int(first_index)
            requested_last = int(last_index)
        except (TypeError, ValueError):
            return False
        if requested_first < 0 and requested_last < 0:
            resolved: tuple[int, ...] = ()
        else:
            first = max(0, requested_first)
            last = max(first, requested_last)
            # One partial row of overscan is useful, but QML cannot request an
            # unbounded all-roster hydration burst through this seam.
            last = min(last, first + self._config.capacity + 5)
            resolved = tuple(range(first, last + 1))
        if resolved == self._visible_row_indices:
            return False
        self._visible_row_indices = resolved
        if self._owner is not None:
            self._owner.avatar_view_changed()
        return True

    def _visible_avatar_entries(
        self,
        snapshot: FriendPulseSnapshot,
    ) -> tuple[Any, ...]:
        projection = project_friend_pulse(
            snapshot,
            privacy_mode=self._config.privacy_mode,
            capacity=self._config.capacity,
            pinned_identities=(self._owner._pinned_fingerprints if self._owner else ()),
        )
        by_identity = {
            entry.identity_fingerprint: entry for entry in snapshot.entries
        }
        entries = tuple(
            by_identity[row.identity_fingerprint]
            for row in projection.rows
            if row.identity_fingerprint in by_identity
        )
        return tuple(
            entries[index]
            for index in self._visible_row_indices
            if 0 <= index < len(entries)
        )

    def configure(self, config: FriendPulseRuntimeConfig) -> None:
        prior_capacity = self._config.capacity
        self._config = config.normalized()
        if self._config.capacity != prior_capacity:
            self._visible_row_indices = tuple(range(self._config.capacity))
        if self._owner is not None:
            self._owner.configure_refresh_minutes(self._config.refresh_minutes)
        snapshot = self.current_snapshot()
        if snapshot is not None:
            self._deliver_snapshot(snapshot)
        if self._owner is not None:
            if self._config.capacity != prior_capacity:
                self._owner.avatar_view_changed()
            else:
                self._owner.request_avatar_hydration()

    @property
    def config(self) -> FriendPulseRuntimeConfig:
        return self._config

    def _wants_rich_avatars(self) -> bool:
        return self._config.privacy_mode == "Rich"

    def _deliver_snapshot(self, snapshot: FriendPulseSnapshot) -> None:
        self._deliver(lambda card: card.on_friend_pulse_runtime_snapshot(snapshot, self._projection(snapshot)))

    def _projection(self, snapshot: FriendPulseSnapshot) -> FriendPulseProjection:
        """The friends as this display's own settings show them."""
        owner = self._owner
        return project_friend_pulse(
            snapshot,
            privacy_mode=self._config.privacy_mode,
            capacity=self._config.capacity,
            avatar_sources=owner._avatar_sources,
            friend_action_identities=owner._friend_steam_ids.keys(),
            pinned_identities=owner._pinned_fingerprints,
        )


def shared_friend_pulse_owner_count() -> int:
    """The living Friend Pulse owners, for cardinality tests."""

    return len(_SharedFriendPulseOwner.owners)


def reset_shared_friend_pulse_runtime_for_tests() -> None:
    """Retire every shared Friend Pulse owner (test isolation only)."""

    _SharedFriendPulseOwner.owners.retire_all_for_tests()
