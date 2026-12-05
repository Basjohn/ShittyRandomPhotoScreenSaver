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


_REAL_DELETE = keyring._delete_created_item  # captured before any fixture replaces it


class _CreatedItem(Item):
    """The wire shape the real cleanup uses: item.call("Delete", "") -> (prompt,)."""
    def __init__(self, owner, secret):
        super().__init__(secret)
        self.owner, self.calls = owner, []

    def call(self, method, signature, *args):
        self.calls.append((method, signature))
        self.owner.items.remove(self)
        return ("/",)


def test_new_key_failed_readback_deletes_only_created_item(collection, monkeypatch):
    created = []
    def corrupt(owner, key):
        item = _CreatedItem(owner, b"malformed")
        owner.items.append(item)
        created.append(item)
        return item
    monkeypatch.setattr(keyring, "_create_key", corrupt)
    monkeypatch.setattr(keyring, "_delete_created_item", _REAL_DELETE)  # the real cleanup, not a mock
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=True)
    assert len(created) == 1 and collection.items == []
    assert created[0].calls == [("Delete", "")]
    # A preexisting malformed key is neither replaced nor deleted.
    bystander = _CreatedItem(collection, b"malformed")
    collection.items = [bystander]
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=True)
    assert collection.items == [bystander] and bystander.calls == [] and len(created) == 1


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


def _siblings(path):
    return sorted(p.name for p in path.parent.iterdir() if p.name != path.name and not p.name.endswith(".lock"))


def test_cancel_before_commit_leaves_prior_file_untouched_and_signout_waits(linux, collection, tmp_path, monkeypatch):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    backend._imap_creds_path.write_bytes(b"prior encrypted bytes")
    backend._imap_email, backend._imap_password = "prior@example.test", "prior"
    request = backend.begin_imap_save("fake@example.test", "fake_password")
    entered, release = threading.Event(), threading.Event()
    original = storage._write_sibling
    def blocked(path, payload):
        entered.set()
        assert release.wait(3), "test did not release the write"
        return original(path, payload)
    monkeypatch.setattr(storage, "_write_sibling", blocked)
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
    assert _siblings(request.path) == []
    backend.clear_imap_credentials()
    assert not request.path.exists()
    assert not backend.install_prepared_imap(storage.PreparedImapSave(request))


def test_cancel_at_the_commit_point_never_needs_a_restore(linux, collection, tmp_path, monkeypatch):
    path = tmp_path / "imap.enc"
    path.write_bytes(b"prior ciphertext")
    request = storage.ImapSaveRequest(path, "fake@example.test", "fake_password")
    original = storage._write_sibling
    def cancel_after_sibling(target, payload):
        written = original(target, payload)
        request.cancel()
        return written
    monkeypatch.setattr(storage, "_write_sibling", cancel_after_sibling)
    writes = []
    monkeypatch.setattr(storage, "atomic_write_bytes", lambda *a: writes.append(a))
    with pytest.raises(RuntimeError, match="cancelled"):
        storage.persist_imap_credentials(request)
    assert path.read_bytes() == b"prior ciphertext" and _siblings(path) == [] and writes == []


def test_failed_replace_keeps_the_prior_file_and_removes_the_sibling(linux, collection, tmp_path, monkeypatch):
    import os
    path = tmp_path / "imap.enc"
    path.write_bytes(b"prior ciphertext")
    request = storage.ImapSaveRequest(path, "fake@example.test", "fake_password")
    def refuse(*args):
        raise OSError("test replace refused")
    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError):
        storage.persist_imap_credentials(request)
    assert path.read_bytes() == b"prior ciphertext" and _siblings(path) == []


def test_clear_after_worker_write_before_gui_commit_refuses_stale_result(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    prepared = storage.persist_imap_credentials(backend.begin_imap_save("fake@example.test", "fake"))
    backend.clear_imap_credentials()
    assert not prepared.request.path.exists()
    assert not backend.install_prepared_imap(prepared)


def test_new_save_invalidates_an_uncommitted_prior_worker(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    old = backend.begin_imap_save("old@example.test", "old")
    current = backend.begin_imap_save("new@example.test", "new")
    with pytest.raises(RuntimeError, match="cancelled"):
        storage.persist_imap_credentials(old)
    assert not backend._imap_creds_path.exists()
    prepared = storage.persist_imap_credentials(current)
    assert backend.install_prepared_imap(prepared)
    assert old.password == "" and current.password == ""


def test_cancel_after_the_commit_point_is_moot_and_disk_and_memory_agree(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    request = backend.begin_imap_save("new@example.test", "new_password")
    prepared = storage.persist_imap_credentials(request)
    request.cancel()                       # destroyed tab / retired page / lifetime end
    request.lifetime = threading.Event(); request.lifetime.set()
    assert backend.install_prepared_imap(prepared)
    assert (backend._imap_email, backend._imap_password) == ("new@example.test", "new_password")
    assert storage.load_imap_credentials(request.path) == ("new@example.test", "new_password")


def test_superseded_committed_save_is_published_when_its_successor_fails(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    first = backend.begin_imap_save("first@example.test", "first_password")
    prepared = storage.persist_imap_credentials(first)
    second = backend.begin_imap_save("second@example.test", "second_password")  # supersedes first
    backend.finish_imap_save(second)                                          # fails verification
    assert backend.install_prepared_imap(prepared)
    assert (backend._imap_email, backend._imap_password) == ("first@example.test", "first_password")
    assert storage.load_imap_credentials(first.path) == ("first@example.test", "first_password")


def test_older_publication_never_overrides_a_newer_one(linux, collection, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    older = storage.persist_imap_credentials(backend.begin_imap_save("old@example.test", "old_password"))
    newer = storage.persist_imap_credentials(backend.begin_imap_save("new@example.test", "new_password"))
    assert backend.install_prepared_imap(newer)
    assert not backend.install_prepared_imap(older)
    assert backend._imap_email == "new@example.test"
    assert storage.load_imap_credentials(older.request.path) == ("new@example.test", "new_password")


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


@pytest.fixture
def windows(monkeypatch):
    if __import__("sys").platform != "win32":
        pytest.skip("real DPAPI")
    from core.gmail import imap_credentials
    monkeypatch.setattr(dpapi, "_PLATFORM", "win32")
    monkeypatch.setattr(imap_credentials, "IS_LINUX", False)


def _mains_imap_reader(path):
    """Copy of main's gmail_bootstrap._load_imap_credentials (git show main:...), without logging."""
    plaintext = dpapi.load_encrypted(path)
    if plaintext is None:
        return None, None
    data = json.loads(plaintext.decode("utf-8"))
    email, password = data.get("email"), data.get("app_password")
    if not email or not password:
        return None, None
    return str(email), str(password)


def test_windows_file_written_by_this_branch_is_read_by_mains_reader(windows, tmp_path):
    from core.gmail.gmail_backend import GmailBackend
    backend = GmailBackend()
    backend._imap_creds_path = tmp_path / "imap.enc"
    request = backend.begin_imap_save("fake@example.test", "fake_password")
    storage.persist_imap_credentials(request)
    blob = request.path.read_bytes()
    assert blob.startswith(b"dpapi::") and b"fake_password" not in blob
    assert _mains_imap_reader(request.path) == ("fake@example.test", "fake_password")
    assert json.loads(dpapi.decrypt_user_data(blob)) == {"email": "fake@example.test", "app_password": "fake_password"}
    backend.deleteLater()


def test_windows_file_written_by_main_is_read_by_this_branch(windows, tmp_path):
    path = tmp_path / "imap.enc"
    # main: save_encrypted(path, json) == encrypt_user_data(data) then path.write_bytes
    path.write_bytes(dpapi.encrypt_user_data(json.dumps({"email": "fake@example.test", "app_password": "fake_password"}).encode("utf-8")))
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")


def test_windows_plain_imap_is_read_through_load_imap_credentials(windows, tmp_path):
    path = tmp_path / "imap.enc"
    original = b'plain::{"email":"fake@example.test","app_password":"fake_password"}'
    path.write_bytes(original)
    assert storage.load_imap_credentials(path) == ("fake@example.test", "fake_password")
    assert path.read_bytes() == original            # Windows reads it exactly as today, unchanged
