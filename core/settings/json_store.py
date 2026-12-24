"""JSON-backed settings storage for SRPSS.

Provides a thin API compatible with the subset of QSettings used by
core.settings.settings_manager.SettingsManager. Internally maintains a flat
mapping of keys → values (where keys match the dotted notation previously
stored in QSettings) while persisting a canonical nested snapshot to disk.
"""
from __future__ import annotations

import itertools
import os
import threading
import weakref
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Mapping, Optional, Tuple

from core.logging.logger import get_logger
from contextlib import contextmanager

from core.product import product_named
from core.settings.change_set import (
    MAIN_OWNER,
    METADATA_PREFIX,
    TERRAIN_OWNER,
    VISUALIZER_OWNER,
    ChangeSet,
    carved_leaf_values,
    carved_leaves_differ,
    state_change_keys,
    visualizer_differs_outside_carved,
    visualizer_values,
)
from core.settings.legacy_setting_aliases import promote_dashboard_section
from core.settings.session_changes import ABSENT, STORE_RELOADED
from core.settings.owner_files import (
    LAYOUT_VERSION,
    OWNERS,
    LoadedProfile,
    QuarantineMove,
    load_profile_files,
)
from core.settings.persistence import (
    PersistenceTicket,
    flush_settings_path,
    get_settings_persistence,
)
from core.settings.structured_roots import (
    ATOMIC_SETTINGS_MAPPING_KEYS,
    STRUCTURED_SETTINGS_ROOTS,
)
from core.settings.sliced_roots import slice_stored, sliced_roots
from core.settings.stored_values import freeze, same_stored_value, share_unchanged
from core.settings.structured_input_compat import promote_legacy_structured_store_shape
from core.settings.widget_theme_input_compat import promote_legacy_widget_theme_state

logger = get_logger(__name__)


SNAPSHOT_VERSION = LAYOUT_VERSION
_STRUCTURED_KEYS = STRUCTURED_SETTINGS_ROOTS
_OWNER_KEY_COUNTER = itertools.count(1)
_OWNER_KEY_LOCK = threading.Lock()


class SettingsDurabilityError(RuntimeError):
    """Raised when a required persistence/load ordering boundary cannot pass."""


def _next_persistence_owner_key() -> int:
    with _OWNER_KEY_LOCK:
        return next(_OWNER_KEY_COUNTER)


class PreviousValues(Mapping):
    """What a change observer is given for ``previous``: each changed key's value before the write, read-only and lazy.

    ``in``, ``keys()``, iteration and ``len`` cost nothing per value; ``previous[key]`` returns that one value as it
    was stored (``session_changes.ABSENT``: the key did not exist): frozen (proposal 3), so it is handed out with no
    copy and an observer may keep it. Valid only during the observer call (the state it reads is the one the write
    replaced). One object is shared by every observer of a write.
    """

    __slots__ = ("_keys", "_state", "_meta")

    def __init__(self, keys: Iterable[str], state: Mapping[str, Any], meta: Mapping[str, Any]) -> None:
        self._keys = tuple(keys)
        self._state = state
        self._meta = meta

    def __contains__(self, key: object) -> bool:
        return key in self._keys

    def __iter__(self) -> Iterator[str]:
        return iter(self._keys)

    def __len__(self) -> int:
        return len(self._keys)

    def __getitem__(self, key: str) -> Any:
        if key not in self._keys:
            raise KeyError(key)
        if key.startswith(METADATA_PREFIX):
            value = self._meta.get(key[len(METADATA_PREFIX):], ABSENT)
        else:
            value = JsonSettingsStore._state_leaf(self._state, key)
        return value            # frozen: a listener may keep it, no copy


class JsonSettingsStore:
    """File-backed replacement for the subset of QSettings we relied on."""

    def __init__(
        self,
        *,
        storage_path: Path,
        profile: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self._path = storage_path
        self._profile = profile
        self._meta: Dict[str, Any] = dict(metadata or {})
        self._data: Dict[str, Any] = {}
        self._manager_cache: Dict[str, Any] = {}
        self._manager_cache_lock = threading.RLock()
        self._lock = threading.RLock()
        # Owners whose file is behind the in-memory state, each with the revision of its latest change. An owner
        # stays here until a request that covers it (revision >= its change) is acknowledged; a failed write keeps
        # every owner, so the retry rewrites exactly what is still owed.
        self._dirty_owners: Dict[str, int] = {}
        # The Visualizer-owned parts and the carved leaves as they were when their owner was last owed a write (or
        # loaded): the value rule that decides ``terrain`` (a carved leaf changed) and spares ``visualizer`` a change
        # only the carved leaves account for. Stored objects, never changed in place, so holding them copies nothing.
        self._visualizer_seen: Dict[tuple, Any] = {}
        self._carved_seen: Dict[tuple, Any] = {}
        # Refused files (``QuarantineMove``) the writer still has to move to ``backups/``, same revision rule.
        self._pending_moves: Dict[QuarantineMove, int] = {}
        self._load_failure_owners: Dict[str, str] = {}
        self._loaded_existing = False
        self._state_revision = 0
        self._durable_state_revision = 0
        self._last_requested_state_revision = -1
        self._last_ticket: PersistenceTicket | None = None
        self._last_persistence_error: Optional[str] = None
        self._persistence_owner_key = _next_persistence_owner_key()
        self._last_load_failure = False
        self._last_load_error: Optional[str] = None
        # The logical change set: keys recorded since the outermost ``change_set()`` opened (None when none is
        # open), how deep the nesting is, the count of real changes recorded (a change marker for callers), and the
        # record of the last committed revision.
        self._open_keys: Optional[set] = None
        self._change_ops = 0
        self._change_observers: list = []
        self._last_change_set: Optional[ChangeSet] = None
        sliced_roots()      # the sliced-root declarations are read once, here, never under the store lock
        self.load()

    # ------------------------------------------------------------------
    # Basic file IO helpers
    # ------------------------------------------------------------------
    @property
    def _dirty(self) -> bool:
        return bool(self._dirty_owners) or bool(self._pending_moves)

    def exists(self) -> bool:
        """Whether this profile has files: its v3 main file, or the one-file profile it was loaded from."""
        with self._lock:
            return self._path.exists() or self._loaded_existing

    def fileName(self) -> str:
        return str(self._path)

    def load(self) -> None:
        """Load snapshot from disk if the file exists."""
        # Flush, revision validation, and install form a retryable optimistic
        # barrier.  A mutation between observation and disk install changes the
        # revision (or leaves the store dirty), forcing another flush instead
        # of allowing old disk state to overwrite new in-memory authority.
        with self._lock:
            if self._open_keys is not None:
                # A load replaces the whole state; inside a set it would discard the set's applied writes (or wait
                # on a writer that needs the lock this set holds). It is a misuse, never a path to wait on.
                raise SettingsDurabilityError("settings load requested inside an open change set")
        for _attempt in range(4):
            with self._lock:
                if self._dirty:
                    self.sync()
                observed_revision = self._state_revision

            if not flush_settings_path(self._path, timeout=5.0):
                raise SettingsDurabilityError(
                    f"settings path durability flush failed before load: {self._path}"
                )

            with self._lock:
                if self._dirty or self._state_revision != observed_revision:
                    continue
                self._load_from_disk_locked()
                # A load replaces the whole state: there are no exact keys, so observers are told with the sentinel.
                self._notify_observers_locked([STORE_RELOADED], {})
                return

        raise SettingsDurabilityError(
            f"settings changed continuously during load boundary: {self._path}"
        )

    def _load_from_disk_locked(self) -> None:
        self._last_load_failure = False
        self._last_load_error = None
        self._load_failure_owners = {}
        try:
            loaded = load_profile_files(self._path, self._profile)
        except OSError as exc:
            raise SettingsDurabilityError(f"settings files could not be read: {self._path}") from exc
        self._loaded_existing = loaded.existed
        if loaded.failures:
            # Per owner: a refused owner starts at defaults and keeps its failure code; the other owner is untouched.
            self._load_failure_owners = dict(loaded.failures)
            self._last_load_failure = True
            self._last_load_error = loaded.failures.get(MAIN_OWNER) or next(iter(loaded.failures.values()))
        if loaded.snapshot is None:
            self._data.clear()
            self._finish_load_locked()
            self._adopt_load_work_locked(loaded)
            return
        snapshot = loaded.snapshot
        payload = loaded.main_payload or {}

        flat: Dict[str, Any] = {}
        for key, value in snapshot.items():
            if key == "custom_preset_backup":
                # Legacy global preset payloads are intentionally retired.
                continue
            if key in _STRUCTURED_KEYS or key in ATOMIC_SETTINGS_MAPPING_KEYS:
                flat[key] = value
                continue
            if isinstance(value, Mapping):
                for subkey, subval in _flatten_section(key, value):
                    flat[subkey] = subval
            else:
                flat[key] = value

        flat, dashboard_repaired = promote_dashboard_section(flat)
        flat, repaired_atomic = _promote_flattened_atomic_mappings(flat)
        if repaired_atomic:
            logger.info(
                "Restored flattened atomic settings mappings while loading %s: %s",
                self._path,
                list(repaired_atomic),
            )

        flat, repaired_roots = promote_legacy_structured_store_shape(flat)
        if repaired_roots:
            logger.info(
                "Promoted flattened structured settings roots while loading %s: %s",
                self._path,
                list(repaired_roots),
            )

        widget_theme_repaired = False
        raw_widget_theme = flat.get("widget_theme")
        if isinstance(raw_widget_theme, Mapping):
            promoted_widget_theme, widget_theme_repaired = (
                promote_legacy_widget_theme_state(raw_widget_theme)
            )
            if widget_theme_repaired:
                flat["widget_theme"] = promoted_widget_theme
                logger.info(
                    "Promoted retired Widget Theme material state while loading %s",
                    self._path,
                )

        # Every stored value frozen (Settings_Architecture, proposal 3): a reader gets it as it is. A sliced
        # root's section is split once here (proposal 1); the disk image stays flat.
        self._data = {key: slice_stored(key, None, freeze(value)) for key, value in flat.items()}
        if loaded.main_payload is not None:
            self._meta = {
                "version": payload.get("version", SNAPSHOT_VERSION),
                "profile": payload.get("profile", self._profile),
                **{
                    name: freeze(value)
                    for name, value in (
                        payload.get("metadata")
                        if isinstance(payload.get("metadata"), Mapping)
                        else {}
                    ).items()
                },
            }
        self._finish_load_locked()
        self._adopt_load_work_locked(loaded)
        if repaired_atomic or repaired_roots or widget_theme_repaired or dashboard_repaired:
            # The in-memory image now differs from disk and must be written once
            # at the next durability boundary. Mark it as a real state revision
            # so a second load does not depend on compatibility promotion again.
            self._mark_changed_locked()

    def _adopt_load_work_locked(self, loaded: LoadedProfile) -> None:
        """What a load leaves for the writer: owners behind this image (a replayed record, a migration, a refused
        owner) and the refused files to move to ``backups/``. The load itself writes nothing."""
        if loaded.dirty_owners or loaded.moves:
            self._mark_changed_locked(loaded.dirty_owners)
            for move in loaded.moves:
                self._pending_moves[move] = self._state_revision

    def _finish_load_locked(self) -> None:
        # Re-loading is a new authoritative state, but owner revisions must
        # remain monotonic because the process writer fences out older state.
        self._state_revision += 1
        self._durable_state_revision = self._state_revision
        self._last_requested_state_revision = self._state_revision
        self._last_ticket = None
        self._last_change_set = None
        self._last_persistence_error = None
        with self._manager_cache_lock:
            self._manager_cache.clear()
        self._dirty_owners.clear()
        self._pending_moves.clear()
        self._visualizer_seen = visualizer_values(self._data)
        self._carved_seen = carved_leaf_values(self._data)

    def manager_cache(self) -> Dict[str, Any]:
        """Return the cache shared by every manager for this store authority."""

        return self._manager_cache

    def manager_cache_lock(self) -> threading.RLock:
        """Return the lock protecting the shared manager read cache."""

        return self._manager_cache_lock

    def manager_operation_lock(self) -> threading.RLock:
        """Return the store-wide lock ordering manager reads and mutations."""

        return self._lock

    def sync(self, *, wait: bool = False, timeout: float = 5.0) -> bool:
        """Submit the current immutable revision to the ordered writer.

        Normal callers return after admission.  ``wait=True`` is the explicit
        durability boundary used by startup, Settings completion, reload, and
        process shutdown.
        """

        with self._lock:
            if self._open_keys is not None:
                # A change set is open on this thread: its revision does not exist yet, so nothing is admitted
                # (a half-applied set must never reach the writer). The caller syncs after the set commits.
                if wait:
                    raise SettingsDurabilityError("settings flush requested inside an open change set")
                return True
            if not self._dirty:
                ticket = self._last_ticket
            elif (
                self._last_requested_state_revision == self._state_revision
                and self._last_ticket is not None
                and self._last_ticket.success is not False
            ):
                ticket = self._last_ticket
            else:
                # Snapshot and admission are one store-ordered transaction.
                # Holding only the store's ordinary data lock here cannot wait
                # on disk; controller.submit() performs bounded in-memory work.
                state_revision = self._state_revision
                controller = get_settings_persistence()
                ticket = controller.submit(
                    owner_key=self._persistence_owner_key,
                    path=self._path,
                    profile=self._profile,
                    snapshot_version=SNAPSHOT_VERSION,
                    state_revision=state_revision,
                    # Shallow: a stored value is never changed in place (``peek``), so the writer may share them.
                    data=dict(self._data),
                    metadata=dict(self._meta),   # its values are frozen
                    callback=self._persistence_completed,
                    owners=frozenset(self._dirty_owners),
                    moves=tuple(self._pending_moves),
                )
                self._last_requested_state_revision = state_revision
                self._last_ticket = ticket

        if wait and ticket is not None:
            return get_settings_persistence().flush_ticket(ticket, timeout=timeout)
        return True

    def flush(self, *, timeout: float = 5.0) -> bool:
        """Wait until the current in-memory revision is durable."""

        return self.sync(wait=True, timeout=timeout)

    def persistence_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            ticket = self._last_ticket
            return {
                "state_revision": self._state_revision,
                "durable_state_revision": self._durable_state_revision,
                "last_requested_state_revision": self._last_requested_state_revision,
                "dirty": self._dirty,
                "last_ticket_revision": ticket.revision if ticket is not None else 0,
                "last_ticket_done": ticket.done if ticket is not None else True,
                "last_ticket_success": ticket.success if ticket is not None else True,
                "last_error": self._last_persistence_error,
            }

    def _persistence_completed(
        self,
        state_revision: int,
        persistence_revision: int,
        success: bool,
        error: Optional[str],
    ) -> None:
        with self._lock:
            if success:
                self._durable_state_revision = max(
                    self._durable_state_revision,
                    int(state_revision),
                )
                # An owner changed after this request was admitted stays owed; every other owner is now durable.
                for owner in [o for o, changed in self._dirty_owners.items() if changed <= int(state_revision)]:
                    del self._dirty_owners[owner]
                for move in [m for m, changed in self._pending_moves.items() if changed <= int(state_revision)]:
                    del self._pending_moves[move]
                self._last_persistence_error = None
            else:
                # Nothing is dropped: the retry carries the same owner set (and any owner changed since).
                self._last_persistence_error = error
        if not success:
            # Emit on the failure edge, outside the store lock. A later successful
            # write clears last_error; without this event the cause disappears.
            logger.warning(
                "[SETTINGS_PERSIST] Write failed state_revision=%d persistence_revision=%d error=%s",
                state_revision, persistence_revision, error,
            )

    def _mark_changed_locked(self, owners: Optional[Iterable[str]] = None, *, by_key: bool = False) -> None:
        """A new revision: the owners named (every owner when unknown: over-write, never under-write) are now owed.

        ``by_key`` says ``owners`` were derived from the changed keys (``owner_of``), which name the Visualizer section
        or Custom cache whole. The value rule then refines them: ``terrain`` is owed when a carved leaf changed,
        whatever key was named, and ``visualizer`` is not owed for a change the carved leaves alone account for.
        """
        self._state_revision += 1
        named = set(OWNERS if owners is None else owners)
        names = set(named)
        carved_now = carved_leaf_values(self._data)
        if carved_leaves_differ(self._carved_seen, carved_now):
            names.add(TERRAIN_OWNER)
        visualizer_now = visualizer_values(self._data)
        if by_key and VISUALIZER_OWNER in names and not visualizer_differs_outside_carved(self._visualizer_seen,
                                                                                          visualizer_now):
            names.discard(VISUALIZER_OWNER)
            if not names:
                names = named       # nothing explains the change: over-write rather than lose it
        if VISUALIZER_OWNER in names:
            self._visualizer_seen = visualizer_now
        if TERRAIN_OWNER in names:
            self._carved_seen = carved_now
        for owner in names:
            self._dirty_owners[owner] = self._state_revision

    def _notify_observers_locked(self, keys: list, previous: Mapping[str, Any]) -> None:
        """Observers run after ``_data`` changed and before the dirty mark: one that raises is logged and skipped, so the
        change is never left unmarked (and the writer never loses it). ``previous`` is ``_previous_values``."""
        for observer in list(self._change_observers):
            try:
                observer(keys, previous)
            except Exception:
                logger.exception("Settings change observer failed; the change is still recorded")

    @staticmethod
    def _state_leaf(state: Mapping[str, Any], key: str) -> Any:
        """The value ``key`` names in a flat state (a flat key, or the child of a structured root), else ``ABSENT``.
        The stored object itself: the caller copies it before it keeps it."""
        if key in state:
            return state[key]
        root, _, name = key.partition(".")
        if name and root in _STRUCTURED_KEYS:
            node = state.get(root)
            if isinstance(node, Mapping) and name in node:
                return node[name]
        return ABSENT

    def _previous_values(self, keys: list, before_state: Mapping[str, Any] | None,
                         before_meta: Mapping[str, Any] | None = None) -> "PreviousValues":
        """The lazy mapping an observer is given: key -> its value before the write (see ``PreviousValues``)."""
        return PreviousValues(keys, before_state if before_state is not None else {},
                              before_meta if before_meta is not None else {})

    def _record_change_locked(self, keys: Iterable[str], before_state: Mapping[str, Any] | None = None,
                              before_meta: Mapping[str, Any] | None = None) -> None:
        """Record real changes: into the open set, or as a revision of their own (a set of one write).

        ``before_state`` (and ``before_meta`` for metadata keys) is the state the write replaced; the write sites build it
        only while an observer is registered, so an idle store copies nothing."""
        keys = list(keys)
        if not keys:
            return
        self._change_ops += 1
        if self._change_observers:
            self._notify_observers_locked(
                keys, self._previous_values(keys, before_state, before_meta) if before_state is not None
                or before_meta is not None else {})
        if self._open_keys is not None:
            self._open_keys.update(keys)
            return
        change = ChangeSet.of(self._state_revision + 1, keys)
        self._mark_changed_locked(change.owners, by_key=True)
        self._last_change_set = change

    @contextmanager
    def change_set(self) -> Iterator[None]:
        """Group the writes made inside into one logical change set: one revision, one exact key list.

        Holds the store lock for the whole body (so no other thread's write joins the set, and nothing reaches the
        writer before the set is complete), nests, and commits what was applied even when the body raises (the data
        is already changed; a revision must say so). A set that changed nothing moves no revision. ``sync`` inside
        the set admits nothing; the caller syncs after it.
        """
        with self._lock:
            outermost = self._open_keys is None
            if outermost:
                self._open_keys = set()
            try:
                yield
            finally:
                if outermost:
                    keys, self._open_keys = self._open_keys, None
                    if keys:
                        change = ChangeSet.of(self._state_revision + 1, keys)
                        self._mark_changed_locked(change.owners, by_key=True)
                        self._last_change_set = change

    @property
    def last_change_set(self) -> Optional[ChangeSet]:
        """The change set of the latest revision a write committed (None before a write, and after a load: a load
        replaces the whole state)."""
        with self._lock:
            return self._last_change_set

    def observe_changes(self, observer) -> Any:
        """Call ``observer(keys, previous)`` for every real change, under the store lock, on the writing thread (so it
        must only record: no store call, no logging, no Qt call that runs anything). The one thing allowed beyond
        recording is POSTING a queued signal emission or event to another thread's loop, which runs nothing here and
        cannot call back into the store (the Settings session's L2-c drain post and L2-d's link do exactly this; a
        direct or blocking connection, or any call that can reach the store, would run under this lock). The keys are exact, also for writes that publish no notice
        (``emit_change=False``). ``previous`` is a lazy read-only ``PreviousValues``: ``previous[key]`` is a copy of that
        key's value before the write, made when read and valid ONLY during this call (read it, never change it)
        (``session_changes.ABSENT``: the key did not exist); a load passes ``{}`` with the ``STORE_RELOADED`` key.
        Returns the function that removes the observer."""
        with self._lock:
            self._change_observers.append(observer)

        def remove() -> None:
            with self._lock:
                if observer in self._change_observers:
                    self._change_observers.remove(observer)
        return remove

    def change_marker(self) -> tuple[int, int]:
        """Moves whenever a write changes the stored state, also inside an open set (where the revision waits)."""
        with self._lock:
            return (self._state_revision, self._change_ops)

    # ------------------------------------------------------------------
    # QSettings-like API surface
    # ------------------------------------------------------------------
    def value(self, key: str, default: Any = None) -> Any:
        """The stored value itself: frozen, so no copy (``thaw`` it to change it)."""
        with self._lock:
            if key in self._data:
                return self._data[key]
            return default

    def peek(self, key: str, default: Any = None) -> Any:
        """The stored value itself, not a copy, as ``value`` returns it.

        A stored value is frozen (proposal 3: a mutation in place raises) and a write replaces a changed container
        with a new one, so what this returns stays as it was read.
        """
        with self._lock:
            return self._data.get(key, default)

    def setValue(self, key: str, value: Any) -> bool:
        """Store ``value``; returns whether the stored state changed.

        The store keeps none of ``value``'s containers, so the caller may keep and change what it handed over. It
        does not copy the whole value either (``share_unchanged``): the parts equal to the stored value stay the
        stored objects and only the containers on a changed path are new, so a write costs what it changes. A
        caller that builds ``value`` from ``peek``ed parts (``SettingsManager.get_widgets_map_to_write``) makes
        both this comparison and the write proportional to its change (Current_Plan 1C.2). A sliced root's section
        under ``key`` is kept as its ``SlicedSection``, a slice nothing changed keeping its identity (proposal 1).
        """
        with self._lock:
            # Missing and explicit JSON null are distinct persisted states.  Using
            # ``dict.get`` here made a first write of ``None`` look unchanged, so
            # canonical nullable defaults could never be seeded durably.
            # "Unchanged" is strict and type-preserving (``same_stored_value``), the one rule of every gate: a
            # writer that alternates 50 and 50.0 for one key is a changing writer and is fixed at its owner.
            present = key in self._data
            if present and same_stored_value(self._data[key], value):
                return False
            # A missing key shares nothing (``None`` holds no parts): the value is stored as a fresh copy.
            old = self._data.get(key)
            stored = slice_stored(key, old, share_unchanged(old, value))
            self._data[key] = stored
            self._record_change_locked(
                state_change_keys(key, old, stored) if present else self._new_key_changes(key, stored),
                ({key: old} if present else {}) if self._change_observers else None)
            return True

    @staticmethod
    def _new_key_changes(key: str, stored: Any) -> list[str]:
        """The keys a first write of ``key`` names (the children of a structured root, else the key)."""
        keys = state_change_keys(key, None, stored)
        return keys or [key]

    @property
    def state_revision(self) -> int:
        """Advanced by every write that changed the stored state (data or metadata); an unchanged write does not.

        ``SettingsManager.set`` compares it around one mutation to publish only real changes (AC-07).
        """
        with self._lock:
            return self._state_revision

    def contains(self, key: str) -> bool:
        with self._lock:
            return key in self._data

    def peek_state_key(self, key: str) -> Any:
        """The stored value a change key names (a flat key, the child of a structured root, ``metadata.<entry>``), or
        ``ABSENT``. The stored object itself, for comparing only (``peek``'s rule)."""
        with self._lock:
            if key.startswith(METADATA_PREFIX):
                return self._meta.get(key[len(METADATA_PREFIX):], ABSENT)
            return self._state_leaf(self._data, key)

    def remove(self, key: str) -> None:
        with self._lock:
            if key in self._data:
                old = self._data.pop(key)
                self._record_change_locked(state_change_keys(key, old, None) or [key],
                                           {key: old} if self._change_observers else None)

    def clear(self) -> None:
        with self._lock:
            old, self._data = self._data, {}
            self._record_change_locked(self._differing_keys(old, {}), old if self._change_observers else None)

    def allKeys(self) -> Iterable[str]:
        with self._lock:
            return list(self._data.keys())

    def setArray(self, key: str, value: Any) -> None:
        self.setValue(key, value)

    # Utility used by SettingsManager.reset_to_defaults to repopulate store
    def replace_all(self, items: Mapping[str, Any]) -> None:
        """Replace the whole state; the parts strictly equal to the stored ones stay the stored objects (``setValue``'s
        rule), so a sliced section's unchanged slices keep their identity."""
        with self._lock:
            new = {k: slice_stored(k, self._data.get(k), share_unchanged(self._data.get(k), v))
                   for k, v in items.items()}
            keys = self._differing_keys(self._data, new)
            if not keys:
                # Strictly the same state: the stored objects stay, no revision moves.
                return
            before, self._data = self._data, new
            self._record_change_locked(keys, before if self._change_observers else None)

    def _differing_keys(self, old: Mapping[str, Any], new: Mapping[str, Any]) -> list[str]:
        """The canonical keys whose stored values differ between two flat states (missing counts as different)."""
        keys: list[str] = []
        for key in {*old, *new}:
            if key in old and key in new:
                keys.extend(state_change_keys(key, old[key], new[key]))
            else:
                keys.extend(state_change_keys(key, old.get(key), new.get(key)) or [key])
        return keys

    # Metadata helpers -------------------------------------------------
    def update_metadata(self, **entries: Any) -> None:
        with self._lock:
            changed = [name for name, value in entries.items()
                       if name not in self._meta or not same_stored_value(self._meta[name], value)]
            if not changed:
                return
            before_meta = dict(self._meta) if self._change_observers else None
            self._meta.update({name: freeze(value) for name, value in entries.items()})
            self._record_change_locked((f"{METADATA_PREFIX}{name}" for name in changed), before_meta=before_meta)

    def metadata(self) -> Mapping[str, Any]:
        with self._lock:
            return dict(self._meta)

    # Load failure helpers ----------------------------------------------
    def had_load_failure(self) -> bool:
        with self._lock:
            return self._last_load_failure

    def load_failure_owners(self) -> Mapping[str, str]:
        """The owners whose file the last load refused, each with its failure code (empty: none)."""
        with self._lock:
            return dict(self._load_failure_owners)

    def last_load_error(self) -> Optional[str]:
        with self._lock:
            return self._last_load_error

    def clear_load_failure_flag(self) -> None:
        with self._lock:
            self._last_load_failure = False
            self._last_load_error = None
            self._load_failure_owners = {}


def determine_storage_path(app_name: str, *, base_dir: Path | None = None) -> Path:
    """Compute the canonical storage path for the given application profile.

    A product's profile (``core.product``) lies in the folder its description names; one that was called otherwise
    before moves there first, if there is none yet. Any other name (a test's, the theme preview's) is a profile of its
    own in an isolated subdirectory, so it can never contaminate a product's settings, and the log says so.
    """
    if base_dir is None:
        base_dir = _default_appdata_dir()
    product = product_named(app_name)
    if product is None:
        logger.info("[SETTINGS] '%s' is no product's profile: a folder of its own, the Screensaver's defaults", app_name)
        folder = f"SRPSS_profiles/{app_name}"
    else:
        folder = product.settings_folder
        for earlier in product.earlier_settings_folders:
            _migrate_profile_directory(product.name, base_dir / earlier, base_dir / folder)
    # ``settings_v3.json`` is the ``main`` owner file; ``settings_v2.json`` beside it is the older one-file profile,
    # which a load only ever reads (``core.settings.owner_files.load_profile_files``).
    return (base_dir / folder / "settings_v3.json").resolve()


def _migrate_profile_directory(name: str, source: Path, destination: Path) -> None:
    """Move the whole former profile once, without replacing a destination."""
    if not source.exists():
        return
    if destination.exists():
        logger.warning("%s settings migration skipped: both %s and %s exist; using the second", name, source, destination)
        return
    try:
        if os.name == "nt":
            # Windows rename fails if the destination appears concurrently.
            os.rename(source, destination)
        else:
            # Linux renameat2 with RENAME_NOREPLACE protects even an empty destination.
            import ctypes
            import errno
            libc = ctypes.CDLL(None, use_errno=True)
            rename = libc.renameat2
            rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            rename.restype = ctypes.c_int
            if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error), str(source), str(destination))
    except FileExistsError:
        logger.warning("%s settings migration conflict: %s already exists; using it", name, destination)
    except FileNotFoundError:
        if destination.exists() and not source.exists():
            logger.info("%s settings migration completed by another process: %s", name, destination)
        else:
            logger.exception("%s settings migration failed from %s to %s", name, source, destination)
            raise
    except Exception:
        logger.exception("%s settings migration failed from %s to %s", name, source, destination)
        raise
    else:
        logger.info("Migrated %s settings from %s to %s", name, source, destination)


_STORE_REGISTRY_LOCK = threading.RLock()
_STORE_REGISTRY: "weakref.WeakValueDictionary[str, JsonSettingsStore]" = (
    weakref.WeakValueDictionary()
)


def get_json_settings_store(
    *,
    storage_path: Path,
    profile: str,
    metadata: Mapping[str, Any] | None = None,
) -> JsonSettingsStore:
    """Return the one live in-process mutable store for a resolved path."""

    resolved = storage_path.resolve()
    registry_key = os.path.normcase(str(resolved))
    with _STORE_REGISTRY_LOCK:
        existing = _STORE_REGISTRY.get(registry_key)
        if existing is not None:
            return existing
        store = JsonSettingsStore(
            storage_path=resolved,
            profile=profile,
            metadata=metadata,
        )
        _STORE_REGISTRY[registry_key] = store
        return store


def _default_appdata_dir() -> Path:
    from core.platform_paths import user_roaming_root

    return user_roaming_root()


def _promote_flattened_atomic_mappings(
    data: Dict[str, Any],
) -> tuple[Dict[str, Any], tuple[str, ...]]:
    """Recover old dotted leaves without overriding a canonical mapping.

    Older JSON round trips serialized ``display.monitor_bindings`` as a map,
    then loaded it into ``display.monitor_bindings.1`` etc. Those old leaves
    must be folded back into the map before SettingsManager starts its one-time
    physical identity capture. Treat only positive numeric monitor labels as
    legacy members; unrelated dotted settings remain untouched.
    """
    repaired: list[str] = []
    for root in sorted(ATOMIC_SETTINGS_MAPPING_KEYS):
        prefix = f"{root}."
        legacy = {
            key: str(key)[len(prefix):]
            for key in list(data)
            if str(key).startswith(prefix)
            and str(key)[len(prefix):].isdecimal()
            and int(str(key)[len(prefix):]) > 0
        }
        if not legacy:
            continue
        canonical = data.get(root)
        restored = dict(canonical) if isinstance(canonical, Mapping) else {}
        for dotted, number in legacy.items():
            restored.setdefault(number, data.pop(dotted))
        data[root] = restored
        repaired.append(root)
    return data, tuple(repaired)


def _flatten_section(prefix: str, mapping: Mapping[str, Any]) -> Iterator[Tuple[str, Any]]:
    for key, value in mapping.items():
        dotted = f"{prefix}.{key}" if prefix else key
        if (isinstance(value, Mapping)
                and prefix not in _STRUCTURED_KEYS
                and dotted not in ATOMIC_SETTINGS_MAPPING_KEYS):
            yield from _flatten_section(dotted, value)
        else:
            yield dotted, value
