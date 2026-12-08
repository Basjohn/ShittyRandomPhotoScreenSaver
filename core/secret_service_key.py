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
import time

from core.logging.logger import get_logger
from core.platform_paths import user_local_root
from core.utils.file_locks import LOCK_WAIT_SECONDS, flock_exclusive

logger = get_logger(__name__)
KEY_LABEL = "SRPSS credential key"
KEY_ATTRIBUTES = {"application": "SRPSS", "purpose": "credential-key"}
KEY_BYTES = 32
_lock = threading.Lock()
BUS_TIMEOUT = 5.0


class SecretServiceUnavailable(RuntimeError):
    """The keyring cannot safely supply the user's encryption key."""


def _connect():
    """Pinned Jeepney 0.9 adapter: bound auth, Hello, sends and every reply.

    prep_socket bounds individual connect/auth operations. Its initial NUL send
    retains the connect timeout; we check the overall deadline before Hello.
    Connections are private and never shared between workers.
    """
    from jeepney.bus import get_bus
    from jeepney.io.blocking import DBusConnection, prep_socket

    deadline = time.monotonic() + BUS_TIMEOUT
    def remaining():
        value = deadline - time.monotonic()
        if value <= 0:
            raise TimeoutError("Secret Service operation deadline exceeded")
        return value

    class BoundedConnection(DBusConnection):
        def send_and_get_reply(self, message, *, timeout=None):
            limit = remaining()
            if timeout is not None:
                limit = min(limit, timeout)
            self.sock.settimeout(limit)
            return super().send_and_get_reply(message, timeout=limit)

    sock = prep_socket(get_bus("SESSION"), timeout=remaining())
    connection = BoundedConnection.__new__(BoundedConnection)
    try:
        sock.settimeout(remaining())
        BoundedConnection.__init__(connection, sock)
        return connection
    except BaseException:
        selector = getattr(connection, "selector", None)
        if selector is not None:
            selector.close()
        sock.close()
        raise


@contextmanager
def _collection():
    import secretstorage
    from secretstorage.util import open_session

    connection = _connect()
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
            raise SecretServiceUnavailable("the keyring is locked; unlock it outside SRPSS")
        yield collection
    finally:
        connection.close()


@contextmanager
def _creation_lock():
    root = user_local_root()
    if root is None:
        raise SecretServiceUnavailable("no per-user state directory")
    directory = root / "SRPSS"
    directory.mkdir(parents=True, exist_ok=True)
    fd = os.open(directory / "credential-key.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        # Another process (saver/Dashboard) may be creating the key right now: wait briefly.
        flock_exclusive(fd)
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
        raise SecretServiceUnavailable("the credential key is locked; unlock it outside SRPSS")
    key = bytes(item.get_secret())
    if len(key) != KEY_BYTES:
        raise SecretServiceUnavailable("the stored credential key is malformed")
    return key


def _delete_created_item(item) -> None:
    """Delete exactly our new item; never invoke the library's interactive delete."""
    prompt, = item.call("Delete", "")
    if prompt != "/":
        raise SecretServiceUnavailable("key cleanup requires a prompt; refused")


def _create_key(collection, key: bytes):
    """Pinned SecretStorage 3.4.1 wire seam, with binary content and no prompts."""
    from secretstorage.util import DBusAddressWrapper, format_secret

    properties = {
        "org.freedesktop.Secret.Item.Label": ("s", KEY_LABEL),
        "org.freedesktop.Secret.Item.Attributes": ("a{ss}", KEY_ATTRIBUTES),
    }
    path, prompt = collection._collection.call(
        "CreateItem", "a{sv}(oayays)b", properties,
        format_secret(collection.session, key, "application/octet-stream"), False,
    )
    if prompt != "/" or path == "/":
        raise SecretServiceUnavailable("key creation requires a prompt; refused")
    # Wrapper construction performs no property I/O: every post-create failure
    # remains inside the caller's exact-path cleanup boundary.
    return DBusAddressWrapper(path, "org.freedesktop.Secret.Item", collection.connection)


def user_key(*, create: bool) -> bytes:
    """Look up the existing key; create only for an explicit encryption request."""
    try:
        if not _lock.acquire(timeout=LOCK_WAIT_SECONDS):
            raise SecretServiceUnavailable("credential key operation already in progress")
        try:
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
                    item = _create_key(collection, key)
                    try:
                        if _read_key(collection) != key:
                            raise SecretServiceUnavailable("credential key creation could not be verified")
                    except Exception:
                        try:
                            _delete_created_item(item)
                        except Exception as cleanup:
                            logger.error("[PLATFORM] Newly created credential key cleanup failed (%s)", type(cleanup).__name__)
                        raise
                    logger.info("[CREDENTIALS] Created credential key in Secret Service")
                return key
        finally:
            _lock.release()
    except Exception as exc:
        # Backend exception messages may contain secret bytes; log only their type. This module's own refusals are
        # fixed text naming the reason (a locked keyring, none running, a refused prompt), so they are logged whole.
        reason = str(exc) if type(exc) is SecretServiceUnavailable else type(exc).__name__
        logger.error("[PLATFORM] Secret Service credential key unavailable (%s)", reason)
        raise SecretServiceUnavailable("Secret Service credential key unavailable") from None


def available() -> bool:
    """Check running/activatable service presence, without probing collection usability."""
    try:
        import secretstorage

        connection = _connect()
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
