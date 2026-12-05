"""Daemon-free security, migration and GUI/worker publication contracts."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
import threading
from types import SimpleNamespace

import pytest

from core import secret_service_key as keyring
from core.windows import dpapi
from core.gmail import imap_credentials as storage
from tests.test_credential_protection import collection, linux, Item, Collection  # noqa: F401


def test_linux_plain_imap_migrates_or_is_removed(linux, collection, tmp_path, monkeypatch):
    path = tmp_path / "imap.enc"
    original = b'plain::{"email":"fake@example.test","app_password":"fake_password"}'
    path.write_bytes(original)
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    assert path.read_bytes().startswith(b"sskey::")
    assert b"fake_password" not in path.read_bytes()
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    path.write_bytes(original)
    collection.items[0].locked = True
    assert storage.load_imap_credentials(path) == (None, None)
    assert not path.exists()


def test_linux_plain_migration_preserves_concurrent_replacement(linux, tmp_path, monkeypatch):
    path = tmp_path / "imap.enc"
    path.write_bytes(b'plain::{"email":"fake@example.test","app_password":"fake"}')
    replacement = b"sskey::another-process-owned-version"
    def failed_encryption(*args, **kwargs):
        path.write_bytes(replacement)
        raise RuntimeError("test-owned replacement during keyring request")
    monkeypatch.setattr(storage, "encrypt_user_data", failed_encryption)
    assert storage.load_imap_credentials(path) == (None, None)
    assert path.read_bytes() == replacement


def test_locked_item_would_unlock_but_never_does(collection):
    item = Item(locked=True, dismissed=False)
    calls = []
    def unlock():
        calls.append("unlock")
        item.locked = False
        return False
    item.unlock = unlock
    collection.items = [item]
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=False)
    assert calls == [] and item.locked


def test_new_key_failed_readback_deletes_only_created_item(collection, monkeypatch):
    created = []
    def corrupt(owner, key):
        item = Item(b"malformed")
        owner.items.append(item)
        created.append(item)
        return item
    monkeypatch.setattr(keyring, "_create_key", corrupt)
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=True)
    assert len(created) == 1 and collection.items == []
    collection.items = [Item(b"malformed")]
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=True)
    assert len(collection.items) == 1 and len(created) == 1


@pytest.mark.parametrize("source", ["steam", "gmail-imap", "gmail-oauth"])
def test_purpose_bound_aes_rejects_cross_file_substitution(linux, collection, source):
    from cryptography.exceptions import InvalidTag
    blob = dpapi.encrypt_user_data(b"fake-purpose-secret", purpose=source)
    assert dpapi.decrypt_user_data(blob, purpose=source) == b"fake-purpose-secret"
    for destination in {"steam", "gmail-imap", "gmail-oauth"} - {source}:
        with pytest.raises(InvalidTag):
            dpapi.decrypt_user_data(blob, purpose=destination)


def test_windows_refuses_sskey_without_attempting_keyring(monkeypatch, tmp_path):
    monkeypatch.setattr(dpapi, "_PLATFORM", "win32")
    def forbidden(**kwargs):
        pytest.fail("Windows must not contact a keyring")
    monkeypatch.setattr(keyring, "user_key", forbidden)
    with pytest.raises(ValueError):
        dpapi.decrypt_user_data(b"sskey::fake")
    assert dpapi.decrypt_user_data(b"plain::legacy") == b"legacy"
    from core.steam.credentials import load_credentials, SteamCredentialError
    path = tmp_path / "steam.enc"
    path.write_bytes(b"sskey::foreign-platform-file")
    def forbidden_decrypt(blob):
        pytest.fail("Steam must reject the foreign prefix before decryption")
    with pytest.raises(SteamCredentialError):
        load_credentials(credentials_path=path, decrypt_func=forbidden_decrypt)
    assert path.read_bytes() == b"sskey::foreign-platform-file"


def test_steam_gui_status_and_input_validation_are_bus_free(linux, monkeypatch, tmp_path):
    from core.steam import credentials
    path = tmp_path / "steam.enc"
    path.write_bytes(b"sskey::unverified")
    monkeypatch.setattr(credentials, "get_steam_credentials_file", lambda profile=None: path)
    def forbidden():
        pytest.fail("GUI status must not make a D-Bus roundtrip")
    monkeypatch.setattr(credentials, "steam_storage_available", forbidden)
    status = credentials.get_storage_status()
    assert status.has_credentials and not status.storage_available
    assert credentials.validate_credential_input("fakeApiKey0123456789", "fake_profile").can_test


def test_imap_io_is_worker_only_and_state_commit_is_gui(linux, collection, tmp_path, monkeypatch):
    from core.gmail.gmail_backend import GmailBackend
    owner_thread = threading.get_ident()
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    threads = []
    original = storage.encrypt_user_data
    def encrypt(*args, **kwargs):
        threads.append(threading.get_ident())
        return original(*args, **kwargs)
    monkeypatch.setattr(storage, "encrypt_user_data", encrypt)
    changes = []
    backend.auth_state_changed.connect(lambda: changes.append(threading.get_ident()))
    request = backend.begin_imap_save("fake@example.test", "fake_password")
    assert threads == [] and not backend._imap_creds_path.exists()
    with ThreadPoolExecutor(max_workers=1) as executor:
        prepared = executor.submit(storage.persist_imap_credentials, request).result(timeout=5)
    assert threads and threads[0] != owner_thread
    assert backend._imap_password is None and changes == []
    assert backend.install_prepared_imap(prepared)
    assert backend._imap_password == "fake_password" and changes == [owner_thread]


class Queue:
    def __init__(self):
        self.tasks = []
    def submit_io_task(self, function, *args, **kwargs):
        self.tasks.append((function, args))


def test_immediate_clear_cannot_delete_a_later_save(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    backend.clear_imap_credentials()
    request = backend.begin_imap_save("new@example.test", "new_password")
    storage.persist_imap_credentials(request)
    assert storage.load_imap_credentials(request.path) == ("new@example.test", "new_password")


def test_cancel_during_replace_rolls_back_and_signout_clears(linux, collection, tmp_path, monkeypatch):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    backend._imap_creds_path.write_bytes(b"prior encrypted bytes")
    backend._imap_email, backend._imap_password = "prior@example.test", "prior"
    request = backend.begin_imap_save("fake@example.test", "fake_password")
    entered, release = threading.Event(), threading.Event()
    original = storage.atomic_write_bytes
    def blocked(path, payload):
        entered.set()
        assert release.wait(3), "test did not release replacement"
        original(path, payload)
    monkeypatch.setattr(storage, "atomic_write_bytes", blocked)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(storage.persist_imap_credentials, request)
        assert entered.wait(3)
        # This GUI call must complete before the blocked worker is released.
        with pytest.raises(RuntimeError, match="could not be removed"):
            backend.clear_imap_credentials()
        assert backend._imap_email == "prior@example.test"
        release.set()
        with pytest.raises(RuntimeError, match="cancelled"):
            future.result(timeout=5)
    assert request.path.read_bytes() == b"prior encrypted bytes"
    backend.clear_imap_credentials()
    assert not request.path.exists()
    assert not backend.install_prepared_imap(storage.PreparedImapSave(request))


def test_clear_after_worker_write_before_gui_commit_refuses_stale_result(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    prepared = storage.persist_imap_credentials(backend.begin_imap_save("fake@example.test", "fake"))
    backend.clear_imap_credentials()
    assert not prepared.request.path.exists()
    assert not backend.install_prepared_imap(prepared)


def test_new_save_or_retirement_invalidates_prior_worker(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    old = backend.begin_imap_save("old@example.test", "old")
    current = backend.begin_imap_save("new@example.test", "new")
    with pytest.raises(RuntimeError, match="cancelled"):
        storage.persist_imap_credentials(old)
    prepared = storage.persist_imap_credentials(current)
    current.cancel()
    assert not backend.install_prepared_imap(prepared)


def test_steam_roundtrip_fixture_is_portable_to_linux(linux, tmp_path, caplog, monkeypatch):
    from tests import test_steam_credentials as steam_tests
    monkeypatch.setattr(steam_tests, "PROTECTED_PREFIX", b"sskey::")
    steam_tests.test_steam_credentials_roundtrip_and_metadata_do_not_leak_secret(tmp_path, caplog)
