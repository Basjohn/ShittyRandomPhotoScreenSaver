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


LEGACY_IMAP = b'plain::{"email":"fake@example.test","app_password":"fake_password"}'


def test_linux_plain_imap_migrates_with_verified_encrypted_write(linux, collection, tmp_path):
    path = tmp_path / "imap.enc"
    path.write_bytes(LEGACY_IMAP)
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    assert path.read_bytes().startswith(b"sskey::")
    assert b"fake_password" not in path.read_bytes()
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")


@pytest.mark.parametrize("failure", [
    keyring.SecretServiceUnavailable("locked"), TimeoutError("deadline"),
    ImportError("no cryptography"), OSError("bus"),
])
def test_linux_plain_imap_is_kept_unused_while_protection_is_unavailable(linux, collection, tmp_path, monkeypatch, failure):
    path = tmp_path / "imap.enc"
    path.write_bytes(LEGACY_IMAP)
    real = storage.encrypt_user_data
    def unavailable(*args, **kwargs):
        raise failure
    monkeypatch.setattr(storage, "encrypt_user_data", unavailable)
    # Never used as a credential, and never deleted because protection is unavailable.
    assert storage.load_imap_credentials(path) == (None, None)
    assert path.read_bytes() == LEGACY_IMAP
    assert storage.load_imap_credentials(path) == (None, None)
    assert path.read_bytes() == LEGACY_IMAP
    # The next load retries and succeeds once protection is back.
    monkeypatch.setattr(storage, "encrypt_user_data", real)
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    assert path.read_bytes().startswith(b"sskey::")


def test_linux_plain_imap_with_locked_keyring_is_kept(linux, collection, tmp_path):
    path = tmp_path / "imap.enc"
    path.write_bytes(LEGACY_IMAP)
    collection.items = [Item(locked=True)]
    assert storage.load_imap_credentials(path) == (None, None)
    assert path.read_bytes() == LEGACY_IMAP


def test_linux_plain_imap_is_not_replaced_by_unverifiable_ciphertext(linux, collection, tmp_path, monkeypatch):
    path = tmp_path / "imap.enc"
    path.write_bytes(LEGACY_IMAP)
    monkeypatch.setattr(storage, "encrypt_user_data", lambda *args, **kwargs: b"sskey::not-decryptable")
    assert storage.load_imap_credentials(path) == (None, None)
    assert path.read_bytes() == LEGACY_IMAP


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


def test_old_unbound_aad_is_not_silently_retried(linux, monkeypatch):
    import base64
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key, nonce = b"k" * 32, b"n" * 12
    monkeypatch.setattr(keyring, "user_key", lambda **kwargs: key)
    old = b"sskey::" + base64.b64encode(nonce + AESGCM(key).encrypt(nonce, b"old-unbound", b"SRPSS credential v1"))
    for purpose in ["steam", "gmail-imap", "gmail-oauth"]:
        with pytest.raises(InvalidTag):
            dpapi.decrypt_user_data(old, purpose=purpose)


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
    assert status.has_credentials and status.storage_available is None
    assert credentials.validate_credential_input("fakeApiKey0123456789", "fake_profile").can_test
    from core.account_setup.controllers import SteamConnectionController
    projected = SteamConnectionController(storage_status_reader=lambda: status).inspect_saved_connection(None)
    assert not projected.storage_checked and projected.identity_ready and projected.key_ready
    assert projected.state != "connected"
    from ui.onboarding import state
    monkeypatch.setattr("core.settings.storage_paths.get_app_data_dir", lambda profile=None: tmp_path)
    assert state.saved_account_states(SimpleNamespace())["steam"]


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
    assert backend._imap_save_request is None and request.password == "" and request.email == ""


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
    assert old.password == "" and current.password == ""


def test_failed_request_release_does_not_cancel_a_newer_request(tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    failed = backend.begin_imap_save("fake@example.test", "failed_password")
    backend.finish_imap_save(failed)
    assert backend._imap_save_request is None and failed.password == ""
    newer = backend.begin_imap_save("new@example.test", "new_password")
    backend.finish_imap_save(failed)
    assert backend._imap_save_request is newer and newer.current()
    backend.cancel_imap_save()
    assert newer.password == "" and backend._imap_save_request is None


def test_steam_roundtrip_fixture_is_portable_to_linux(linux, tmp_path, caplog, monkeypatch):
    from tests import test_steam_credentials as steam_tests
    monkeypatch.setattr(steam_tests, "PROTECTED_PREFIX", b"sskey::")
    steam_tests.test_steam_credentials_roundtrip_and_metadata_do_not_leak_secret(tmp_path, caplog)


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_cancelled_rollback_failure_is_loud_and_removes_owned_new_file(linux, collection, tmp_path, monkeypatch, caplog, cleanup_fails):
    path = tmp_path / "imap.enc"
    path.write_bytes(b"prior ciphertext")
    request = storage.ImapSaveRequest(path, "fake@example.test", "fake_password")
    original_write = storage.atomic_write_bytes
    writes = []
    sentinel = "fake secret must never be in logs"
    def fail_rollback(target, payload):
        writes.append(payload)
        if len(writes) == 1:
            original_write(target, payload)
            request.cancel()
        else:
            raise OSError(sentinel)
    monkeypatch.setattr(storage, "atomic_write_bytes", fail_rollback)
    if cleanup_fails:
        original_unlink = type(path).unlink
        def fail_unlink(target, *args, **kwargs):
            if target == path:
                raise OSError(sentinel)
            return original_unlink(target, *args, **kwargs)
        monkeypatch.setattr(type(path), "unlink", fail_unlink)
    with pytest.raises(RuntimeError, match="rollback|cleanup"):
        storage.persist_imap_credentials(request)
    assert "rollback failed (OSError)" in caplog.text
    assert sentinel not in caplog.text
    if cleanup_fails:
        assert "saved file needs removal (OSError)" in caplog.text
        assert path.read_bytes().startswith(b"sskey::")
    else:
        assert not path.exists()


def _busy_flock(busy_attempts):
    attempts = []
    def flock(fd, flags):
        attempts.append(flags)
        if len(attempts) <= busy_attempts:
            raise BlockingIOError(11, "busy")
    return SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=flock), attempts


def test_briefly_busy_cross_process_file_lock_is_waited_for(linux, collection, tmp_path, monkeypatch):
    fake, attempts = _busy_flock(3)
    monkeypatch.setitem(__import__("sys").modules, "fcntl", fake)
    path = tmp_path / "imap.enc"
    path.write_bytes(dpapi.encrypt_user_data(b'{"email":"fake@example.test","app_password":"fake"}', purpose="gmail-imap"))
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake")
    assert len(attempts) == 4


def test_cross_process_file_lock_wait_is_bounded_and_signout_does_not_wait(linux, tmp_path, monkeypatch):
    from core.utils import file_locks
    fake, attempts = _busy_flock(10 ** 9)
    monkeypatch.setitem(__import__("sys").modules, "fcntl", fake)
    monkeypatch.setattr(storage, "LOCK_WAIT_SECONDS", 0.1)
    with pytest.raises(TimeoutError):
        storage.load_imap_credentials(tmp_path / "imap.enc")
    attempts.clear()
    with pytest.raises(TimeoutError):
        storage.remove_imap_credentials(tmp_path / "imap.enc")
    assert len(attempts) == 1


def test_briefly_busy_key_creation_lock_and_process_lock_are_waited_for(linux, tmp_path, monkeypatch):
    fake, attempts = _busy_flock(3)
    monkeypatch.setitem(__import__("sys").modules, "fcntl", fake)
    monkeypatch.setattr(keyring, "user_local_root", lambda: tmp_path)
    monkeypatch.setattr(keyring, "_collection", lambda: nullcontext(Collection([Item()])))
    holder = threading.Thread(target=lambda: (keyring._lock.acquire(), threading.Event().wait(0.2), keyring._lock.release()))
    holder.start()
    while not keyring._lock.locked():
        threading.Event().wait(0.005)
    assert keyring.user_key(create=True) == b"k" * 32
    holder.join()
    assert len(attempts) == 4


def test_key_lock_wait_is_bounded(linux, monkeypatch):
    monkeypatch.setattr(keyring, "LOCK_WAIT_SECONDS", 0.1)
    assert keyring._lock.acquire(timeout=1)
    try:
        with pytest.raises(keyring.SecretServiceUnavailable):
            keyring.user_key(create=False)
    finally:
        keyring._lock.release()
