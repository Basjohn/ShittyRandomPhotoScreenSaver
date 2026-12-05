"""Qt-free IMAP storage, legacy Linux adoption and cancellable worker requests."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import threading

from core.logging.logger import get_logger
from core.platform_paths import IS_LINUX
from core.utils.atomic_files import atomic_write_bytes
from core.utils.file_locks import LOCK_WAIT_SECONDS, flock_exclusive
from core.windows.dpapi import decrypt_user_data, encrypt_user_data

logger = get_logger(__name__)
PURPOSE = "gmail-imap"
_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


@contextmanager
def _file_lock(path: Path, *, fail_fast: bool = False):
    """Every Linux IMAP migration/write/delete participates in the same protocol."""
    with _locks_guard:
        local_lock = _locks.setdefault(path.absolute(), threading.Lock())
    acquired = local_lock.acquire(blocking=False) if fail_fast else local_lock.acquire(timeout=LOCK_WAIT_SECONDS)
    if not acquired:
        raise TimeoutError("IMAP credential file is busy")
    try:
        if not IS_LINUX:
            yield
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path.with_name(path.name + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            # Sign-out (GUI thread) tries once; workers wait a bounded time.
            flock_exclusive(fd, 0.0 if fail_fast else LOCK_WAIT_SECONDS)
            yield
        finally:
            os.close(fd)
    finally:
        local_lock.release()


def load_imap_credentials(path: Path) -> tuple[str | None, str | None]:
    with _file_lock(path):
        try:
            blob = path.read_bytes()
        except FileNotFoundError:
            return None, None
        if IS_LINUX and blob.startswith(b"plain::"):
            # The legacy plaintext is adopted only at this IMAP seam, and is NEVER
            # used as a credential on Linux. The file is replaced only by a
            # successful, read-back-verified encrypted write; whenever protection
            # is unavailable (locked keyring, no daemon, deadline, busy lock) it
            # stays exactly where it is and migration is retried at the next load.
            try:
                plaintext = blob[len(b"plain::"):]
                data = json.loads(plaintext.decode("utf-8"))
                if not isinstance(data, dict) or not data.get("email") or not data.get("app_password"):
                    raise ValueError("invalid legacy IMAP credentials")
                protected = encrypt_user_data(plaintext, purpose=PURPOSE)
                if decrypt_user_data(protected, purpose=PURPOSE) != plaintext:
                    raise RuntimeError("encrypted IMAP credentials failed verification")
                if path.read_bytes() != blob:
                    raise RuntimeError("IMAP file changed during migration")
                atomic_write_bytes(path, protected)
                if path.read_bytes() != protected:
                    raise RuntimeError("encrypted IMAP credentials failed read-back")
                logger.info("[GMAIL_BACKEND] Migrated legacy Linux IMAP credentials to protected storage")
            except Exception as exc:
                logger.warning("[GMAIL_BACKEND] Legacy Linux IMAP credentials kept unused until protection is available (%s)", type(exc).__name__)
                return None, None
        else:
            plaintext = decrypt_user_data(blob, purpose=PURPOSE)
            data = json.loads(plaintext.decode("utf-8"))
        email, password = data.get("email"), data.get("app_password")
        return (str(email), str(password)) if email and password else (None, None)


@dataclass(repr=False)
class ImapSaveRequest:
    path: Path
    email: str
    password: str
    cancelled: threading.Event = field(default_factory=threading.Event)
    lifetime: threading.Event | None = None
    publication_lock: threading.Lock = field(default_factory=threading.Lock)

    def current(self) -> bool:
        return not self.cancelled.is_set() and not (self.lifetime is not None and self.lifetime.is_set())

    def cancel(self) -> None:
        # GUI cancellation never waits on disk, crypto or a worker mutex.
        self.cancelled.set()
        self.release()

    def release(self) -> None:
        self.email = ""
        self.password = ""


@dataclass(frozen=True, repr=False)
class PreparedImapSave:
    request: ImapSaveRequest


def persist_imap_credentials(request: ImapSaveRequest) -> PreparedImapSave:
    """Worker-only disk/crypto operation; cancelled requests never publish."""
    if not request.current():
        raise RuntimeError("IMAP save was cancelled")
    data = json.dumps({"email": request.email, "app_password": request.password}).encode("utf-8")
    protected = encrypt_user_data(data, purpose=PURPOSE)
    with request.publication_lock:
        with _file_lock(request.path):
            if not request.current():
                raise RuntimeError("IMAP save was cancelled")
            previous = request.path.read_bytes() if request.path.exists() else None
            if IS_LINUX:
                atomic_write_bytes(request.path, protected)
            else:
                # Preserve Windows DPAPI format and direct-write behavior.
                request.path.write_bytes(protected)
            if not request.current():
                # A cancellation that arrived during replacement is resolved on
                # this worker, before releasing the shared file/publication gate.
                try:
                    if request.path.read_bytes() == protected:
                        if previous is None:
                            request.path.unlink()
                        elif IS_LINUX:
                            atomic_write_bytes(request.path, previous)
                        else:
                            request.path.write_bytes(previous)
                except Exception as rollback:
                    logger.error("[GMAIL_BACKEND] Cancelled IMAP save rollback failed (%s)", type(rollback).__name__)
                    try:
                        if request.path.read_bytes() == protected:
                            request.path.unlink()
                    except Exception as cleanup:
                        logger.critical("[GMAIL_BACKEND] Cancelled IMAP credential cleanup failed; saved file needs removal (%s)", type(cleanup).__name__)
                        raise RuntimeError("Cancelled IMAP credential cleanup failed") from None
                    raise RuntimeError("Cancelled IMAP save rollback failed; replacement was removed") from None
                raise RuntimeError("IMAP save was cancelled during publication")
    return PreparedImapSave(request)


def remove_imap_credentials(path: Path) -> None:
    """Explicit signout: fail fast if a writer is active, never queue deletion."""
    with _file_lock(path, fail_fast=True):
        path.unlink(missing_ok=True)
