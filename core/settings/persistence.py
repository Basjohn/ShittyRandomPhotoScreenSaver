"""Process-scoped ordered persistence for canonical settings snapshots.

Settings mutation remains owned by :class:`SettingsManager`.  This module owns
only the blocking durability work: JSON serialization, temporary-file writes,
flush/fsync, and atomic replacement.  It deliberately does not use
``ThreadManager`` because settings durability spans runtime generations and
must remain available while display/widget workers are being retired.
"""

from __future__ import annotations

import atexit
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from core.logging.logger import get_logger
from core.settings.owner_files import (
    OWNERS,
    RecordEntry,
    build_record,
    owner_paths,
    parse_record,
    record_path,
    replay_action,
    serialize_owner,
    serialize_record,
    sha256_hex,
    split_snapshot,
)
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS

logger = get_logger(__name__)


_CompletionCallback = Callable[[int, int, bool, Optional[str]], None]


class PersistenceTicket:
    """Waitable acknowledgement for one accepted persistence revision."""

    def __init__(self, *, revision: int, path: Path) -> None:
        self.revision = int(revision)
        self.path = path
        self._event = threading.Event()
        self._success: Optional[bool] = None
        self._error: Optional[str] = None

    @property
    def done(self) -> bool:
        return self._event.is_set()

    @property
    def success(self) -> Optional[bool]:
        return self._success if self.done else None

    @property
    def error(self) -> Optional[str]:
        return self._error if self.done else None

    def wait(self, timeout: float | None = None) -> bool:
        if not self._event.wait(timeout):
            return False
        return self._success is True

    def _complete(self, *, success: bool, error: Optional[str]) -> None:
        self._success = bool(success)
        self._error = error
        self._event.set()


@dataclass
class _WriteRequest:
    owner_key: int
    path: Path
    profile: str
    snapshot_version: int
    state_revision: int
    persistence_revision: int
    data: Dict[str, Any]
    metadata: Dict[str, Any]
    callback: _CompletionCallback
    enqueued_ns: int
    tickets: list[PersistenceTicket] = field(default_factory=list)
    # The owners this request must write (None: every owner). A newer pending request of the same store supersedes
    # the older one and carries the union of both owner sets.
    owners: Optional[frozenset] = None
    # Files the loader refused (``QuarantineMove``): moved to ``backups/`` before anything is written.
    moves: tuple = ()


class OrderedSettingsPersistence:
    """One process-owned writer for all settings profiles in this process."""

    def __init__(self) -> None:
        self._condition = threading.Condition(threading.RLock())
        self._pending: dict[int, _WriteRequest] = {}
        self._owner_order: deque[int] = deque()
        self._inflight: Optional[_WriteRequest] = None
        self._accepting = True
        self._stop_requested = False
        self._next_revision = 0
        self._latest_state_revision_by_owner: dict[int, int] = {}

        self._enqueued = 0
        self._coalesced = 0
        self._writes_started = 0
        self._writes_completed = 0
        self._writes_failed = 0
        self._queue_high_water = 0
        self._last_submitted_revision = 0
        self._last_durable_revision = 0
        self._writer_lag_total_ns = 0
        self._writer_lag_max_ns = 0
        self._write_total_ns = 0
        self._write_max_ns = 0
        self._flush_count = 0
        self._flush_total_ns = 0
        self._flush_max_ns = 0
        self._flush_timeouts = 0
        self._close_duration_ns = 0
        self._close_timed_out = False

        self._thread = threading.Thread(
            target=self._run,
            name="SRPSSSettingsWriter",
            daemon=True,
        )
        self._thread.start()

    @property
    def accepting(self) -> bool:
        with self._condition:
            return self._accepting

    @property
    def writer_thread(self) -> threading.Thread:
        return self._thread

    def submit(
        self,
        *,
        owner_key: int,
        path: Path,
        profile: str,
        snapshot_version: int,
        state_revision: int,
        data: Dict[str, Any],
        metadata: Dict[str, Any],
        callback: _CompletionCallback,
        owners: Optional[frozenset] = None,
        moves: tuple = (),
    ) -> PersistenceTicket:
        """Accept one immutable store snapshot without doing file I/O.

        ``owners`` names the owner files the snapshot must rewrite (None: all of them); ``moves`` the refused files
        to move to ``backups/`` first.
        """

        with self._condition:
            if not self._accepting:
                raise RuntimeError("settings persistence writer is closing")

            self._next_revision += 1
            persistence_revision = self._next_revision
            ticket = PersistenceTicket(
                revision=persistence_revision,
                path=path,
            )
            request = _WriteRequest(
                owner_key=int(owner_key),
                path=path,
                profile=str(profile),
                snapshot_version=int(snapshot_version),
                state_revision=int(state_revision),
                persistence_revision=persistence_revision,
                data=data,
                metadata=metadata,
                callback=callback,
                enqueued_ns=time.perf_counter_ns(),
                tickets=[ticket],
                owners=None if owners is None else frozenset(owners),
                moves=tuple(moves),
            )

            latest_state_revision = self._latest_state_revision_by_owner.get(
                request.owner_key,
                -1,
            )
            if request.state_revision < latest_state_revision:
                raise ValueError(
                    "out-of-order settings snapshot: "
                    f"owner={request.owner_key} state_revision={request.state_revision} "
                    f"latest={latest_state_revision}"
                )
            self._latest_state_revision_by_owner[request.owner_key] = max(
                latest_state_revision,
                request.state_revision,
            )

            previous = self._pending.get(request.owner_key)
            if previous is not None:
                # The same store owner supplied a newer complete snapshot.  It
                # includes every prior mutation, so pending (not in-flight)
                # revisions may share the newer durable acknowledgement.
                request.tickets = [*previous.tickets, ticket]
                # The newer snapshot is complete, but the owner files the older request still owed are owed to
                # this one: pending {visualizer} then {main} writes both, once.
                if previous.owners is None or request.owners is None:
                    request.owners = None
                else:
                    request.owners = previous.owners | request.owners
                request.moves = tuple(dict.fromkeys((*previous.moves, *request.moves)))
                self._pending[request.owner_key] = request
                self._coalesced += 1
            else:
                self._pending[request.owner_key] = request
                self._owner_order.append(request.owner_key)

            self._enqueued += 1
            self._last_submitted_revision = persistence_revision
            depth = len(self._pending) + (1 if self._inflight is not None else 0)
            self._queue_high_water = max(self._queue_high_water, depth)
            self._condition.notify()
            return ticket

    def flush_ticket(
        self,
        ticket: PersistenceTicket | None,
        *,
        timeout: float = 5.0,
    ) -> bool:
        if ticket is None:
            return True
        started_ns = time.perf_counter_ns()
        success = ticket.wait(max(0.0, float(timeout)))
        elapsed_ns = time.perf_counter_ns() - started_ns
        with self._condition:
            self._record_flush_locked(elapsed_ns, timed_out=not ticket.done)
        return success

    def flush_path(self, path: Path, *, timeout: float = 5.0) -> bool:
        resolved = path.resolve()
        with self._condition:
            tickets: list[PersistenceTicket] = []
            if self._inflight is not None and self._inflight.path == resolved:
                tickets.extend(self._inflight.tickets)
            for request in self._pending.values():
                if request.path == resolved:
                    tickets.extend(request.tickets)
        return self._wait_tickets(tickets, timeout=timeout)

    def flush_all(self, *, timeout: float = 5.0) -> bool:
        with self._condition:
            tickets = self._outstanding_tickets_locked()
        return self._wait_tickets(tickets, timeout=timeout)

    def close(self, *, timeout: float = 5.0) -> dict[str, Any]:
        started_ns = time.perf_counter_ns()
        with self._condition:
            self._accepting = False
            self._stop_requested = True
            tickets = self._outstanding_tickets_locked()
            self._condition.notify_all()

        deadline = time.monotonic() + max(0.0, float(timeout))
        tickets_ok = self._wait_tickets(
            tickets,
            timeout=max(0.0, deadline - time.monotonic()),
        )
        self._thread.join(max(0.0, deadline - time.monotonic()))
        timed_out = self._thread.is_alive() or any(not ticket.done for ticket in tickets)
        with self._condition:
            self._close_duration_ns = time.perf_counter_ns() - started_ns
            self._close_timed_out = timed_out
            metrics = self.metrics_snapshot()
        metrics["close_success"] = bool(tickets_ok and not timed_out)
        return metrics

    def metrics_snapshot(self) -> dict[str, Any]:
        with self._condition:
            lag_records = self._writes_started
            write_records = self._writes_completed + self._writes_failed
            return {
                "active": self._thread.is_alive(),
                "accepting": self._accepting,
                "queue_depth": len(self._pending)
                + (1 if self._inflight is not None else 0),
                "queue_high_water": self._queue_high_water,
                "enqueued": self._enqueued,
                "coalesced": self._coalesced,
                "writes_started": self._writes_started,
                "writes_completed": self._writes_completed,
                "writes_failed": self._writes_failed,
                "last_submitted_revision": self._last_submitted_revision,
                "last_durable_revision": self._last_durable_revision,
                "writer_lag_avg_ms": (
                    self._writer_lag_total_ns / lag_records / 1_000_000.0
                    if lag_records
                    else 0.0
                ),
                "writer_lag_max_ms": self._writer_lag_max_ns / 1_000_000.0,
                "write_avg_ms": (
                    self._write_total_ns / write_records / 1_000_000.0
                    if write_records
                    else 0.0
                ),
                "write_max_ms": self._write_max_ns / 1_000_000.0,
                "flush_count": self._flush_count,
                "flush_avg_ms": (
                    self._flush_total_ns / self._flush_count / 1_000_000.0
                    if self._flush_count
                    else 0.0
                ),
                "flush_max_ms": self._flush_max_ns / 1_000_000.0,
                "flush_timeouts": self._flush_timeouts,
                "close_duration_ms": self._close_duration_ns / 1_000_000.0,
                "close_timed_out": self._close_timed_out,
                "writer_alive": self._thread.is_alive(),
            }

    def _wait_tickets(
        self,
        tickets: list[PersistenceTicket],
        *,
        timeout: float,
    ) -> bool:
        started_ns = time.perf_counter_ns()
        deadline = time.monotonic() + max(0.0, float(timeout))
        success = True
        for ticket in tickets:
            remaining = max(0.0, deadline - time.monotonic())
            if not ticket.wait(remaining):
                success = False
                if not ticket.done:
                    break
        elapsed_ns = time.perf_counter_ns() - started_ns
        timed_out = any(not ticket.done for ticket in tickets)
        with self._condition:
            self._record_flush_locked(elapsed_ns, timed_out=timed_out)
        return bool(success and not timed_out)

    def _record_flush_locked(self, elapsed_ns: int, *, timed_out: bool) -> None:
        self._flush_count += 1
        self._flush_total_ns += int(elapsed_ns)
        self._flush_max_ns = max(self._flush_max_ns, int(elapsed_ns))
        if timed_out:
            self._flush_timeouts += 1

    def _outstanding_tickets_locked(self) -> list[PersistenceTicket]:
        tickets: list[PersistenceTicket] = []
        if self._inflight is not None:
            tickets.extend(self._inflight.tickets)
        for request in self._pending.values():
            tickets.extend(request.tickets)
        return tickets

    def _run(self) -> None:
        while True:
            with self._condition:
                while not self._owner_order and not self._stop_requested:
                    self._condition.wait()
                if not self._owner_order:
                    if self._stop_requested:
                        return
                    continue
                owner_key = self._owner_order.popleft()
                request = self._pending.pop(owner_key, None)
                if request is None:
                    continue
                self._inflight = request
                self._writes_started += 1
                lag_ns = max(0, time.perf_counter_ns() - request.enqueued_ns)
                self._writer_lag_total_ns += lag_ns
                self._writer_lag_max_ns = max(self._writer_lag_max_ns, lag_ns)

            write_started_ns = time.perf_counter_ns()
            error: Optional[str] = None
            try:
                _write_snapshot(request)
                success = True
            except Exception as exc:  # pragma: no cover - exact OS errors vary
                success = False
                error = f"{type(exc).__name__}: {exc}"
            elapsed_ns = time.perf_counter_ns() - write_started_ns

            with self._condition:
                self._write_total_ns += elapsed_ns
                self._write_max_ns = max(self._write_max_ns, elapsed_ns)
                if success:
                    self._writes_completed += 1
                    self._last_durable_revision = max(
                        self._last_durable_revision,
                        request.persistence_revision,
                    )
                else:
                    self._writes_failed += 1

            try:
                request.callback(
                    request.state_revision,
                    request.persistence_revision,
                    success,
                    error,
                )
            except Exception:
                pass
            for ticket in request.tickets:
                ticket._complete(success=success, error=error)
            with self._condition:
                # Keep the request discoverable by flush_path()/flush_all()
                # until every acknowledgement is visible.  Otherwise a flush
                # racing the disk-write -> ticket handoff could return early.
                self._inflight = None
                self._condition.notify_all()


def _nested_snapshot(data: Mapping[str, Any]) -> Dict[str, Any]:
    """The store's flat key space as the nested snapshot the owner files hold."""
    # ``data`` shares its values with the live store (a shallow snapshot: the store never changes a stored value in
    # place), so nothing it holds is changed here: a section container is always this writer's own dict.
    snapshot: Dict[str, Any] = {}
    owned: set[str] = set()
    for key, value in data.items():
        if key in STRUCTURED_SETTINGS_ROOTS and isinstance(value, Mapping):
            snapshot[key] = value
            owned.discard(key)
            continue
        if "." in key:
            section, subkey = key.split(".", 1)
            container = snapshot.get(section)
            if isinstance(container, dict):
                if section not in owned:
                    container = dict(container)
                    snapshot[section] = container
                    owned.add(section)
                container[subkey] = value
            else:
                snapshot[section] = {subkey: value}
                owned.add(section)
        else:
            snapshot[key] = value
            owned.discard(key)
    return snapshot


def _write_snapshot(request: _WriteRequest) -> None:
    """Commit one request to the owner files (writer thread only).

    Single owner: serialise it, temp file + fsync, one atomic replace (S1-S3). Several owners: C0 first finishes a
    foreign unfinished commit, then both payloads are serialised (C1), a redo record holding the new bytes is made
    durable (C2) and replaced into place, which is the commit point (C3), then each owner file is replaced (C4, C5)
    and the record is deleted (C6, best effort). A crash after C3 is finished by the next loader or writer from the
    record, so every crash shows all-old or all-new. Owner files nobody changed are never touched.
    """
    parts = split_snapshot(_nested_snapshot(request.data))
    owners = [owner for owner in OWNERS if request.owners is None or owner in request.owners]
    paths = owner_paths(request.path)
    request.path.parent.mkdir(parents=True, exist_ok=True)

    # Preserve refused bytes before admitting a replacement commit. A backup failure fails this request, so the
    # store retains its dirty owners and pending quarantine for retry; logging and continuing could destroy the
    # only recoverable authored bytes. Copy ALL queued files before removing any orphan: a later backup can fail.
    # A refused owner being replaced stays in place until the atomic commit, so a crash cannot orphan intact files.
    replaced = {paths[owner] for owner in owners}
    for move in request.moves:
        try:
            _move_to_backups(move.path, move.kind, move.sha256, keep_original=True)
        except Exception as exc:
            logger.error("[SETTINGS_PERSIST] Refusing settings commit: quarantine failed for %s file %s: %s",
                         move.kind, move.path, exc)
            raise OSError(f"quarantine failed for {move.path}: {exc}") from exc
    # All backups are durable. Retire unadopted orphan paths before creating main, otherwise a crash could make
    # them appear to belong to the new profile. A retirement failure also fails the request; already removed orphans
    # remain recoverable in backups, and the store retains the remaining moves for retry.
    for move in request.moves:
        if move.path not in replaced and _file_digest(move.path) == move.sha256:
            try:
                move.path.unlink()
            except OSError as exc:
                logger.error("[SETTINGS_PERSIST] Refusing settings commit: backed-up file retirement failed for %s: %s",
                             move.path, exc)
                raise
    own_leftover = _finish_foreign_record(request.path)                                           # C0

    payloads = {
        owner: serialize_owner(owner, profile=request.profile, partition=parts[owner],
                               metadata=request.metadata, version=request.snapshot_version)
        for owner in owners
    }                                                                                              # S1 / C1
    if len(owners) == 1:
        _write_replace(paths[owners[0]], payloads[owners[0]])                                      # S2, S3
        if own_leftover:
            _remove_record(request.path)
    elif owners:
        entries = [
            RecordEntry(name=owner, old_sha256=_file_digest(paths[owner]),
                        new_sha256=sha256_hex(payloads[owner]), data=payloads[owner])
            for owner in owners
        ]
        _write_replace(record_path(request.path), serialize_record(build_record(os.getpid(), entries)))  # C2, C3
        for owner in owners:
            _write_replace(paths[owner], payloads[owner])                                          # C4, C5
        _remove_record(request.path)                                                               # C6


def _write_durable_temp(temp_path: Path, data: bytes) -> None:
    """Write ``data`` to ``temp_path`` and fsync it (the temp-write seam of every owner file and the record)."""
    with temp_path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _write_replace(target: Path, data: bytes) -> None:
    """Replace ``target`` with ``data`` atomically and durably, through a temp file in the same directory."""
    temp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        _write_durable_temp(temp_path, data)
        _atomic_replace_durable(temp_path, target)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _move_to_backups(path: Path, kind: str, expected_sha256: Optional[str], *, keep_original: bool = False) -> None:
    """Move a refused file to ``backups/<name>.<kind>-<utc>`` (atomic rename, same directory tree); with
    ``keep_original`` copy it and leave the file in place (the caller replaces it atomically next).

    Only while its bytes still are the ones the loader refused: a good file another process wrote since stays.
    """
    if _file_digest(path) is None or (expected_sha256 is not None and _file_digest(path) != expected_sha256):
        return
    backups = path.parent / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    destination = backups / f"{path.name}.{kind}-{stamp}"
    counter = 1
    while destination.exists():
        destination = backups / f"{path.name}.{kind}-{stamp}-{counter}"
        counter += 1
    if keep_original:
        _write_replace(destination, path.read_bytes())
        logger.warning("[SETTINGS_PERSIST] Kept a copy of %s file %s at %s", kind, path, destination)
        return
    os.replace(path, destination)
    logger.warning("[SETTINGS_PERSIST] Moved %s file %s to %s", kind, path, destination)


def _file_digest(path: Path) -> Optional[str]:
    try:
        return sha256_hex(path.read_bytes())
    except FileNotFoundError:
        return None


def _remove_record(main_path: Path) -> None:
    """Delete the redo record (C6); a failure is logged, never a failed write (the commit is complete)."""
    try:
        record_path(main_path).unlink(missing_ok=True)
    except Exception:
        logger.warning("[SETTINGS_PERSIST] Could not delete the redo record %s", record_path(main_path), exc_info=True)


def _finish_foreign_record(main_path: Path) -> bool:
    """C0: finish a redo record another process left (digest-guarded), then remove it.

    Returns True when the record found is this process's own leftover (it is superseded by this commit's own C3, or
    removed after a single-owner commit), False when there was none or it has been finished here.
    """
    path = record_path(main_path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return False
    record = parse_record(raw)
    if record is None:
        logger.warning("[SETTINGS_PERSIST] Setting aside an unreadable redo record %s", path)
        try:
            # Best effort like every set-aside: a load never reads an unreadable record, and the next cross-owner
            # commit's own record replaces it, so a failure here must not refuse the save.
            _move_to_backups(path, "corrupt", sha256_hex(raw))
        except Exception:
            logger.warning("[SETTINGS_PERSIST] Could not set aside the unreadable redo record %s", path, exc_info=True)
        return False
    if record.pid == os.getpid():
        return True
    paths = owner_paths(main_path)
    for entry in record.entries:
        action = replay_action(entry, _file_digest(paths[entry.name]))
        if action == "adopt":
            _write_replace(paths[entry.name], entry.data)
        elif action == "superseded":
            logger.warning("[SETTINGS_PERSIST] Redo record for %s is superseded by a later write; left as is", entry.name)
    _remove_record(main_path)
    return False


# Windows can transiently deny replacement while another process/thread has the
# JSON open without FILE_SHARE_DELETE (AV/indexers and a concurrent settings
# reader are common examples).  Settings writes are already serialized onto the
# process-owned persistence worker, so a tiny bounded retry here does not add a
# timer/poller or block Qt.  The only accepted outcome remains the same atomic
# durable replacement.
_WINDOWS_ATOMIC_REPLACE_RETRY_DELAYS = (0.010, 0.025, 0.050, 0.100)
_WINDOWS_TRANSIENT_REPLACE_ERRORS = {5, 32}  # ACCESS_DENIED, SHARING_VIOLATION


def _windows_move_file_ex_durable_once(temp_path: Path, target_path: Path) -> None:
    import ctypes

    movefile_replace_existing = 0x00000001
    movefile_write_through = 0x00000008
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    move_file_ex = kernel32.MoveFileExW
    move_file_ex.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    move_file_ex.restype = ctypes.c_int
    if not move_file_ex(
        str(temp_path),
        str(target_path),
        movefile_replace_existing | movefile_write_through,
    ):
        raise ctypes.WinError(ctypes.get_last_error())


def _is_transient_windows_replace_error(exc: BaseException) -> bool:
    return int(getattr(exc, "winerror", 0) or 0) in _WINDOWS_TRANSIENT_REPLACE_ERRORS


def _atomic_replace_windows_durable(temp_path: Path, target_path: Path) -> None:
    """Bounded Windows atomic replacement tolerant of transient sharing races."""

    for retry_delay in (*_WINDOWS_ATOMIC_REPLACE_RETRY_DELAYS, None):
        try:
            _windows_move_file_ex_durable_once(temp_path, target_path)
            return
        except OSError as exc:
            if retry_delay is None or not _is_transient_windows_replace_error(exc):
                raise
            time.sleep(retry_delay)


def _atomic_replace_durable(temp_path: Path, target_path: Path) -> None:
    """Atomically replace *target_path* with platform durability semantics."""

    if os.name == "nt":
        _atomic_replace_windows_durable(temp_path, target_path)
        return

    os.replace(temp_path, target_path)
    # POSIX requires the containing directory entry to be flushed separately
    # from the file contents.  Unsupported directory fsync is a real write
    # failure because callers use flush() as a durability acknowledgement.
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    directory_fd = os.open(str(target_path.parent), directory_flags)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


_CONTROLLER_LOCK = threading.RLock()
_CONTROLLER: Optional[OrderedSettingsPersistence] = None
_CONTROLLER_CLOSING = False


def get_settings_persistence() -> OrderedSettingsPersistence:
    global _CONTROLLER
    with _CONTROLLER_LOCK:
        if _CONTROLLER_CLOSING:
            raise RuntimeError("settings persistence is closing")
        if _CONTROLLER is None or not _CONTROLLER.accepting:
            _CONTROLLER = OrderedSettingsPersistence()
        return _CONTROLLER


def flush_settings_path(path: Path, *, timeout: float = 5.0) -> bool:
    with _CONTROLLER_LOCK:
        controller = _CONTROLLER
    if controller is None:
        return True
    return controller.flush_path(path, timeout=timeout)


def flush_settings_persistence(*, timeout: float = 5.0) -> bool:
    with _CONTROLLER_LOCK:
        controller = _CONTROLLER
    if controller is None:
        return True
    return controller.flush_all(timeout=timeout)


def flush_and_close_settings_persistence(
    *,
    timeout: float = 5.0,
) -> dict[str, Any]:
    global _CONTROLLER, _CONTROLLER_CLOSING
    with _CONTROLLER_LOCK:
        if _CONTROLLER_CLOSING:
            controller = _CONTROLLER
            if controller is None:
                return _empty_metrics()
            metrics = controller.metrics_snapshot()
            metrics["close_success"] = False
            return metrics
        _CONTROLLER_CLOSING = True
        controller = _CONTROLLER
    try:
        if controller is None:
            return _empty_metrics()
        metrics = controller.close(timeout=timeout)
        return metrics
    finally:
        with _CONTROLLER_LOCK:
            if controller is None or not controller.writer_thread.is_alive():
                _CONTROLLER = None
                _CONTROLLER_CLOSING = False


def terminal_settings_durability_state(metrics: Mapping[str, Any]) -> str:
    """Classify final settings durability independently of recovered history.

    ``writes_failed`` is historical telemetry.  A failed intermediate revision
    may be superseded by a later durable snapshot, so it must not by itself make
    the terminal boundary look corrupt once the writer has fully caught up.
    """

    submitted = int(metrics.get("last_submitted_revision", 0) or 0)
    durable = int(metrics.get("last_durable_revision", 0) or 0)
    terminal_failure = (
        bool(metrics.get("close_timed_out", False))
        or bool(metrics.get("writer_alive", False))
        or int(metrics.get("queue_depth", 0) or 0) > 0
        or not bool(metrics.get("close_success", True))
        or durable < submitted
    )
    if terminal_failure:
        return "failed"
    if int(metrics.get("writes_failed", 0) or 0) > 0:
        return "recovered"
    return "clean"


def _empty_metrics() -> dict[str, Any]:
    return {
        "active": False,
        "accepting": False,
        "queue_depth": 0,
        "queue_high_water": 0,
        "enqueued": 0,
        "coalesced": 0,
        "writes_started": 0,
        "writes_completed": 0,
        "writes_failed": 0,
        "last_submitted_revision": 0,
        "last_durable_revision": 0,
        "writer_lag_avg_ms": 0.0,
        "writer_lag_max_ms": 0.0,
        "write_avg_ms": 0.0,
        "write_max_ms": 0.0,
        "flush_count": 0,
        "flush_avg_ms": 0.0,
        "flush_max_ms": 0.0,
        "flush_timeouts": 0,
        "close_duration_ms": 0.0,
        "close_timed_out": False,
        "writer_alive": False,
        "close_success": True,
    }


def _atexit_close() -> None:
    try:
        flush_and_close_settings_persistence(timeout=2.0)
    except Exception:
        pass


atexit.register(_atexit_close)
