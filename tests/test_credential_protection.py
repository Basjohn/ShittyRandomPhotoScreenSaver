"""Platform seams, real AES-GCM and mocked Secret Service (no daemon or UI)."""
from contextlib import nullcontext
import base64
import json
import sys
from types import SimpleNamespace

import pytest

from core.utils.atomic_files import atomic_write_bytes
from core.windows import dpapi
from core import secret_service_key as keyring


class Item:
    def __init__(self, secret=b"k" * 32, locked=False, dismissed=False):
        self.secret, self.locked, self.dismissed = secret, locked, dismissed

    def is_locked(self):
        return self.locked

    def unlock(self):
        if not self.dismissed:
            self.locked = False
        return self.dismissed

    def get_secret(self):
        return self.secret


class Collection(Item):
    def __init__(self, items=(), **kwargs):
        super().__init__(**kwargs)
        self.items = list(items)
        self.created = 0

    def search_items(self, attributes):
        assert attributes == keyring.KEY_ATTRIBUTES
        return self.items

    def create_item(self, label, attributes, secret, *, replace, content_type):
        assert content_type == "application/octet-stream"
        assert replace is False
        self.created += 1
        item = Item(secret)
        self.items.append(item)
        return item


@pytest.fixture
def linux(monkeypatch):
    pytest.importorskip("cryptography.hazmat.primitives.ciphers.aead")
    monkeypatch.setattr(dpapi, "_PLATFORM", "linux")
    monkeypatch.setattr("core.steam.credentials.IS_LINUX", True)
    monkeypatch.setattr("core.gmail.gmail_oauth.IS_LINUX", True)
    monkeypatch.setattr("core.gmail.imap_credentials.IS_LINUX", True)
    monkeypatch.setitem(sys.modules, "fcntl", SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=lambda *args: None))


@pytest.fixture
def collection(monkeypatch):
    collection = Collection()
    monkeypatch.setattr(keyring, "_collection", lambda: nullcontext(collection))
    monkeypatch.setattr(keyring, "_creation_lock", nullcontext)
    monkeypatch.setattr(keyring, "_create_key", lambda owner, key: owner.create_item(keyring.KEY_LABEL, keyring.KEY_ATTRIBUTES, key, replace=False, content_type="application/octet-stream"))
    monkeypatch.setattr(keyring, "_delete_created_item", lambda item: collection.items.remove(item))
    return collection


def test_real_aes_roundtrip_distinct_nonces_and_no_secret(linux, collection):
    secret = b"fake credential secret"
    first, second = dpapi.encrypt_user_data(secret), dpapi.encrypt_user_data(secret)
    assert first.startswith(b"sskey::") and first != second
    assert secret not in first
    assert dpapi.decrypt_user_data(first) == secret
    assert dpapi.decrypt_user_data(second) == secret
    assert collection.created == 1


@pytest.mark.parametrize("damage", ["tamper", "wrong-key", "truncated", "invalid-base64"])
def test_aes_rejects_damage(linux, collection, damage):
    blob = dpapi.encrypt_user_data(b"fake secret")
    raw = bytearray(base64.b64decode(blob[7:]))
    if damage == "tamper":
        raw[-1] ^= 1
        blob = b"sskey::" + base64.b64encode(raw)
    elif damage == "wrong-key":
        collection.items[0].secret = b"z" * 32
    elif damage == "truncated":
        blob = b"sskey::" + base64.b64encode(raw[:20])
    else:
        blob = b"sskey::!invalid"
    with pytest.raises(Exception):
        dpapi.decrypt_user_data(blob)


def test_lookup_never_creates_and_key_changes_are_observed(collection):
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=False)
    assert collection.created == 0
    first = keyring.user_key(create=True)
    assert len(first) == 32
    collection.items[0].secret = b"x" * 32
    assert keyring.user_key(create=False) == b"x" * 32
    collection.items[0].locked = collection.items[0].dismissed = True
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=False)


@pytest.mark.parametrize("problem", ["absent", "locked", "malformed", "duplicate", "create-failure"])
def test_keyring_failure_never_persists(linux, collection, monkeypatch, tmp_path, caplog, problem):
    sentinel = "fake-secret-must-not-be-logged"
    if problem == "absent":
        def unavailable():
            raise RuntimeError(sentinel)
        monkeypatch.setattr(keyring, "_collection", unavailable)
    elif problem in {"locked", "cancelled"}:
        collection.items = [Item(locked=True, dismissed=True)]
    elif problem == "malformed":
        collection.items = [Item(b"bad")]
    elif problem == "duplicate":
        collection.items = [Item(), Item()]
    else:
        def rejected(*args, **kwargs):
            raise RuntimeError(sentinel)
        collection.create_item = rejected
    path = tmp_path / "credential.bin"
    with pytest.raises(keyring.SecretServiceUnavailable):
        atomic_write_bytes(path, dpapi.encrypt_user_data(sentinel.encode()))
    assert not path.exists()
    path.write_bytes(b"existing")
    with pytest.raises(keyring.SecretServiceUnavailable):
        atomic_write_bytes(path, dpapi.encrypt_user_data(sentinel.encode()))
    assert path.read_bytes() == b"existing"
    assert sentinel not in caplog.text
    # The log names the reason: this module's own refusals whole, a backend's exception by its type only.
    reason = {"absent": "(RuntimeError)", "locked": "(the credential key is locked; unlock it outside SRPSS)",
              "malformed": "(the stored credential key is malformed)",
              "duplicate": "(multiple SRPSS credential keys; refusing ambiguous key)",
              "create-failure": "(RuntimeError)"}[problem]
    assert f"Secret Service credential key unavailable {reason}" in caplog.text


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_plaintext_and_foreign_blobs_refused(monkeypatch, platform):
    monkeypatch.setattr(dpapi, "_PLATFORM", platform)
    for blob in [b"plain::fake-secret", b"dpapi::aGVsbG8=", b"garbage"]:
        with pytest.raises((ValueError, OSError)):
            dpapi.decrypt_user_data(blob)
    if platform == "darwin":
        with pytest.raises(OSError):
            dpapi.encrypt_user_data(b"secret")
        assert not dpapi.protected_storage_available()


@pytest.mark.skipif(sys.platform != "win32", reason="requires real Windows DPAPI")
def test_windows_legacy_read_and_native_roundtrip(monkeypatch):
    monkeypatch.setattr(dpapi, "_PLATFORM", "win32")
    assert dpapi.decrypt_user_data(b"plain::legacy") == b"legacy"
    blob = dpapi.encrypt_user_data(b"fake windows secret")
    assert blob.startswith(b"dpapi::")
    assert dpapi.decrypt_user_data(blob) == b"fake windows secret"


def test_production_steam_and_gmail_bootstrap_roundtrip(linux, collection, tmp_path):
    from core.steam import credentials
    from core.gmail import gmail_bootstrap

    payload = credentials.SteamCredentialPayload(api_key="fake_key", profile_identifier="fake_profile")
    path, metadata = tmp_path / "steam.bin", tmp_path / "steam_meta.json"
    credentials.save_credentials(payload, credentials_path=path, meta_path=metadata)
    assert credentials.load_credentials(credentials_path=path).api_key == payload.api_key
    assert payload.api_key not in metadata.read_text()
    gmail_path = tmp_path / "imap.bin"
    gmail_path.write_bytes(dpapi.encrypt_user_data(
        json.dumps({"email": "fake@example.com", "app_password": "fake_password"}).encode(), purpose="gmail-imap"))
    assert gmail_bootstrap._load_imap_credentials(gmail_path) == ("fake@example.com", "fake_password")
    assert list(tmp_path.glob("*.tmp")) == []


def test_steam_availability_uses_keyring_without_reading_secrets(linux, monkeypatch):
    from core.steam import credentials
    monkeypatch.setattr(keyring, "available", lambda: True)
    assert credentials.steam_storage_available()
    monkeypatch.setattr(keyring, "available", lambda: False)
    assert not credentials.steam_storage_available()


def test_linux_atomic_save_keeps_old_payload_on_replace_failure(linux, collection, tmp_path, monkeypatch):
    from core.utils import atomic_files
    path = tmp_path / "credential.bin"
    atomic_write_bytes(path, dpapi.encrypt_user_data(b"old"))
    previous = path.read_bytes()
    def reject(*args):
        raise PermissionError("test-owned locked target")
    monkeypatch.setattr(atomic_files.os, "replace", reject)
    with pytest.raises(PermissionError):
        atomic_write_bytes(path, dpapi.encrypt_user_data(b"new"))
    assert path.read_bytes() == previous
    assert len(list(tmp_path.iterdir())) == 1


def test_collection_absent_locked_or_cancelled(monkeypatch):
    import sys
    for service, locked, dismissed in [(False, False, False), (True, True, False)]:
        collection = Collection(locked=locked, dismissed=dismissed)
        backend = SimpleNamespace(dbus_init=lambda: SimpleNamespace(close=lambda: None), check_service_availability=lambda connection: service,
                                  Collection=lambda connection, session: collection)
        connection = SimpleNamespace(close=lambda: None)
        monkeypatch.setattr(keyring, "_connect", lambda: connection)
        monkeypatch.setitem(sys.modules, "secretstorage", backend)
        monkeypatch.setitem(sys.modules, "secretstorage.util", SimpleNamespace(open_session=lambda connection: SimpleNamespace(encrypted=True)))
        with pytest.raises(keyring.SecretServiceUnavailable):
            with keyring._collection():
                pass
        assert collection.locked == locked


def test_available_never_unlocks_or_reads(monkeypatch):
    import sys
    connection = SimpleNamespace(close=lambda: None)
    backend = SimpleNamespace(dbus_init=lambda: SimpleNamespace(close=lambda: None), check_service_availability=lambda connection: True)
    monkeypatch.setattr(keyring, "_connect", lambda: connection)
    monkeypatch.setitem(sys.modules, "secretstorage", backend)
    assert keyring.available()


def test_gmail_oauth_and_imap_production_writers(linux, collection, tmp_path):
    from datetime import datetime, timedelta
    from core.gmail.gmail_oauth import GmailOAuthManager, GmailCredentials
    from core.gmail.gmail_backend import GmailBackend
    from core.gmail.gmail_bootstrap import _load_oauth_credentials, _load_imap_credentials

    path = tmp_path / "oauth.enc"
    manager = GmailOAuthManager(token_path=path)
    creds = GmailCredentials("fake_access", "fake_refresh", "Bearer", datetime.now() + timedelta(hours=1), "fake_scope")
    manager._save_credentials(creds)
    assert _load_oauth_credentials(path).access_token == creds.access_token
    backend = GmailBackend(oauth_manager=manager)
    backend._imap_creds_path = tmp_path / "imap.enc"
    from core.gmail.imap_credentials import persist_imap_credentials
    prepared = persist_imap_credentials(backend.begin_imap_save("fake@example.com", "fake_password"))
    assert backend.install_prepared_imap(prepared)
    assert _load_imap_credentials(backend._imap_creds_path) == ("fake@example.com", "fake_password")


def test_all_callers_preserve_existing_credentials_on_key_failure(linux, collection, tmp_path):
    from datetime import datetime
    from core.gmail.gmail_oauth import GmailOAuthManager, GmailCredentials
    from core.gmail.gmail_backend import GmailBackend
    from core.gmail.gmail_bootstrap import _write_encrypted_atomic
    from core.steam.credentials import save_credentials, SteamCredentialPayload

    path = tmp_path / "old.enc"
    path.write_bytes(b"old ciphertext")
    collection.items = [Item(b"malformed")]
    manager = GmailOAuthManager(token_path=path)
    manager._save_credentials(GmailCredentials("fake", None, "Bearer", datetime.now(), "fake"))
    assert path.read_bytes() == b"old ciphertext"
    backend = GmailBackend(oauth_manager=manager)
    backend._imap_creds_path = path
    from core.gmail.imap_credentials import CredentialStorageUnavailable, persist_imap_credentials
    # IMAP's own storage failure (8bab27509: callers say Gmail accepted the credentials), caused by the key failure.
    with pytest.raises(CredentialStorageUnavailable) as stored:
        persist_imap_credentials(backend.begin_imap_save("fake@example.com", "fake_password"))
    assert isinstance(stored.value.__cause__, keyring.SecretServiceUnavailable)
    assert backend._imap_password is None
    with pytest.raises(keyring.SecretServiceUnavailable):
        _write_encrypted_atomic(path, b"fake")
    metadata = tmp_path / "meta.json"
    with pytest.raises(keyring.SecretServiceUnavailable):
        save_credentials(SteamCredentialPayload("fake", "fake"), credentials_path=path, meta_path=metadata)
    assert not metadata.exists()
    assert path.read_bytes() == b"old ciphertext"


def test_linux_callers_preserve_files_on_atomic_replace_failure(linux, collection, tmp_path, monkeypatch):
    from datetime import datetime
    from core.gmail.gmail_oauth import GmailOAuthManager, GmailCredentials
    from core.gmail.gmail_bootstrap import _write_encrypted_atomic
    from core.steam.credentials import save_credentials, SteamCredentialPayload, SteamCredentialError
    from core.utils import atomic_files

    path = tmp_path / "old.enc"
    path.write_bytes(b"old ciphertext")
    foreign_temp = tmp_path / "old.enc.tmp"
    foreign_temp.write_bytes(b"another writer owns this")
    def reject(*args):
        raise PermissionError("test-owned locked target")
    monkeypatch.setattr(atomic_files.os, "replace", reject)
    manager = GmailOAuthManager(token_path=path)
    manager._save_credentials(GmailCredentials("fake", None, "Bearer", datetime.now(), "fake"))
    with pytest.raises(PermissionError):
        _write_encrypted_atomic(path, b"fake")
    with pytest.raises(SteamCredentialError):
        save_credentials(SteamCredentialPayload("fake", "fake"), credentials_path=path, meta_path=tmp_path / "meta.json")
    assert path.read_bytes() == b"old ciphertext"
    assert foreign_temp.read_bytes() == b"another writer owns this"
    assert {p.name for p in tmp_path.iterdir()} == {path.name, foreign_temp.name}


@pytest.mark.parametrize("encrypted", [False, True])
def test_verified_encrypted_session_and_existing_collection_only(monkeypatch, caplog, encrypted):
    calls = []
    connection = SimpleNamespace(close=lambda: calls.append("closed"))
    session = SimpleNamespace(encrypted=encrypted)
    collection = Collection()
    def lookup(conn, *, session):
        assert conn is connection and session.encrypted
        calls.append("lookup")
        return collection
    backend = SimpleNamespace(dbus_init=lambda: connection, check_service_availability=lambda conn: True, Collection=lookup)
    monkeypatch.setattr(keyring, "_connect", lambda: connection)
    monkeypatch.setitem(sys.modules, "secretstorage", backend)
    monkeypatch.setitem(sys.modules, "secretstorage.util", SimpleNamespace(open_session=lambda conn: session))
    if encrypted:
        with keyring._collection() as actual:
            assert actual is collection
        assert calls == ["lookup", "closed"]
    else:
        with pytest.raises(keyring.SecretServiceUnavailable):
            with keyring._collection():
                pytest.fail("unencrypted session admitted")
        assert calls == ["closed"]
        assert "Refusing unencrypted Secret Service session" in caplog.text


def test_missing_collection_never_calls_create(monkeypatch):
    calls = []
    connection = SimpleNamespace(close=lambda: calls.append("closed"))
    def missing(*args, **kwargs):
        calls.append("lookup")
        raise keyring.SecretServiceUnavailable("default collection absent")
    backend = SimpleNamespace(dbus_init=lambda: connection, check_service_availability=lambda conn: True, Collection=missing)
    monkeypatch.setattr(keyring, "_connect", lambda: connection)
    monkeypatch.setitem(sys.modules, "secretstorage", backend)
    monkeypatch.setitem(sys.modules, "secretstorage.util", SimpleNamespace(open_session=lambda conn: SimpleNamespace(encrypted=True)))
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=False)
    assert calls == ["lookup", "closed"]
