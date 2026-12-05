"""Per-user AES key held only in the Linux Secret Service keyring.

Every operation consults the keyring: locking or deleting a key takes effect on
the next operation. The process mutex and per-user flock serialize first use
across saver/Dashboard processes; an existing key is never replaced.
"""
from __future__ import annotations

from contextlib import contextmanager
import os
import secrets
import threading

from core.logging.logger import get_logger
from core.platform_paths import user_local_root

logger = get_logger(__name__)
KEY_LABEL = "SRPSS credential key"
KEY_ATTRIBUTES = {"application": "SRPSS", "purpose": "credential-key"}
KEY_BYTES = 32
_lock = threading.Lock()


class SecretServiceUnavailable(RuntimeError):
    """The keyring cannot safely supply the user's encryption key."""


@contextmanager
def _collection():
    import secretstorage
    from secretstorage.util import open_session

    connection = secretstorage.dbus_init()
    try:
        if not secretstorage.check_service_availability(connection):
            raise SecretServiceUnavailable("no Secret Service keyring is running")
        session = open_session(connection)
        if not session.encrypted:
            logger.error("[PLATFORM] Refusing unencrypted Secret Service session; credential key was not transferred")
            raise SecretServiceUnavailable("encrypted Secret Service session required")
        # Direct lookup never creates a missing default collection, including on reads.
        collection = secretstorage.Collection(connection, session=session)
        if collection.is_locked():
            dismissed = collection.unlock()
            if dismissed or collection.is_locked():
                raise SecretServiceUnavailable("the keyring stayed locked")
        yield collection
    finally:
        connection.close()


@contextmanager
def _creation_lock():
    import fcntl  # Linux only; never imported by the Windows credential path.

    root = user_local_root()
    if root is None:
        raise SecretServiceUnavailable("no per-user state directory")
    directory = root / "SRPSS"
    directory.mkdir(parents=True, exist_ok=True)
    fd = os.open(directory / "credential-key.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # Closing releases the lock, including on failure.


def _read_key(collection) -> bytes | None:
    items = list(collection.search_items(KEY_ATTRIBUTES))
    if len(items) > 1:
        raise SecretServiceUnavailable("multiple SRPSS credential keys; refusing ambiguous key")
    if not items:
        return None
    item = items[0]
    if item.is_locked():
        dismissed = item.unlock()
        if dismissed or item.is_locked():
            raise SecretServiceUnavailable("the credential key stayed locked")
    key = bytes(item.get_secret())
    if len(key) != KEY_BYTES:
        raise SecretServiceUnavailable("the stored credential key is malformed")
    return key


def user_key(*, create: bool) -> bytes:
    """Look up the existing key; create only for an explicit encryption request."""
    try:
        with _lock:
            # Reads never create a key or state directory.
            if not create:
                with _collection() as collection:
                    key = _read_key(collection)
                if key is None:
                    raise SecretServiceUnavailable("no SRPSS credential key")
                return key
            with _creation_lock(), _collection() as collection:
                key = _read_key(collection)
                if key is None:
                    key = secrets.token_bytes(KEY_BYTES)
                    collection.create_item(KEY_LABEL, KEY_ATTRIBUTES, key, replace=False)
                    if _read_key(collection) != key:
                        raise SecretServiceUnavailable("credential key creation could not be verified")
                    logger.info("[CREDENTIALS] Created credential key in Secret Service")
                return key
    except Exception as exc:
        # Backend exception messages may contain secret bytes; log only their type.
        logger.error("[PLATFORM] Secret Service credential key unavailable (%s)", type(exc).__name__)
        raise SecretServiceUnavailable("Secret Service credential key unavailable") from None


def available() -> bool:
    """Check running/activatable service presence, without probing collection usability."""
    try:
        import secretstorage

        connection = secretstorage.dbus_init()
        try:
            result = bool(secretstorage.check_service_availability(connection))
            if not result:
                logger.warning("[PLATFORM] Secret Service is not running; credential storage unavailable")
            return result
        finally:
            connection.close()
    except Exception as exc:
        logger.warning("[PLATFORM] Secret Service unavailable (%s)", type(exc).__name__)
        return False
