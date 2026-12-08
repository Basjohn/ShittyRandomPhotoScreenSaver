"""Focused parity bars for presentation-neutral Guided Setup account operations."""
from __future__ import annotations

import sys
from types import SimpleNamespace

from core.account_setup import controllers


def test_steam_saved_connection_status_is_non_decrypting_and_reports_callback(monkeypatch) -> None:
    seen = []
    status = controllers.SteamConnectionController(
        seen.append,
        storage_status_reader=lambda: SimpleNamespace(
            storage_available=True, has_credentials=True, message="unused"
        ),
    ).inspect_saved_connection(None, explicit=True)

    assert status.state == "connected"
    assert status.feedback == "Connected Successfully"
    assert seen == [status]


def test_steam_controller_validates_before_dpapi_save(monkeypatch) -> None:
    # Controller flow under available strict storage (DPAPI on Windows; Linux has none yet).
    monkeypatch.setattr("core.steam.credentials.steam_storage_available", lambda: True)
    saved = []
    emitted = []
    monkeypatch.setattr(
        controllers,
        "validate_connection",
        lambda **_kwargs: SimpleNamespace(status=controllers.SteamResultStatus.SUCCESS),
    )
    monkeypatch.setattr(controllers, "save_credentials", lambda credential, **_kwargs: saved.append(credential))

    status = controllers.SteamConnectionController(emitted.append).test_and_save_credentials(
        "abcdef0123456789abcdef0123456789", "76561197960265728"
    )

    assert status.state == "connected"
    assert len(saved) == 1
    assert saved[0].profile_identifier == "76561197960265728"
    assert emitted == [status]



def test_steam_storage_failure_after_an_accepted_key_says_steam_accepted_it(monkeypatch) -> None:
    emitted = []
    monkeypatch.setattr("core.steam.credentials.steam_storage_available", lambda: True)
    monkeypatch.setattr(controllers, "validate_connection",
                        lambda **_kwargs: SimpleNamespace(status=controllers.SteamResultStatus.SUCCESS))
    def fail(credential, **_kwargs): raise RuntimeError("Secret Service credential key unavailable")
    monkeypatch.setattr(controllers, "save_credentials", fail)

    status = controllers.SteamConnectionController(emitted.append).test_and_save_credentials(
        "abcdef0123456789abcdef0123456789", "76561197960265728"
    )

    assert status.state == "error" and status.message.startswith("Steam accepted the API key")
    assert "unchanged" in status.message and emitted == [status]


def test_steam_controller_drops_verified_save_after_lifetime_closes(monkeypatch) -> None:
    # Controller flow under available strict storage (DPAPI on Windows; Linux has none yet).
    monkeypatch.setattr("core.steam.credentials.steam_storage_available", lambda: True)
    saved = []
    emitted = []
    monkeypatch.setattr(
        controllers,
        "validate_connection",
        lambda **_kwargs: SimpleNamespace(status=controllers.SteamResultStatus.SUCCESS),
    )
    monkeypatch.setattr(controllers, "save_credentials", lambda credential, **_kwargs: saved.append(credential))
    lifetime = iter((True, False))

    status = controllers.SteamConnectionController(emitted.append).test_and_save_credentials(
        "abcdef0123456789abcdef0123456789",
        "76561197960265728",
        is_current=lambda: next(lifetime),
    )

    assert status.state == "cancelled"
    assert saved == []
    assert emitted == []

def test_gmail_imap_controller_only_saves_after_a_successful_test() -> None:
    events = []

    class Backend:
        status_text = "Enter email & app password"

        def test_imap_credentials(self, _email, _password):
            return False

        def save_imap_credentials(self, *_args):
            events.append("save")

    result = controllers.GmailConnectionController().test_imap(
        Backend(), "user@example.test", "application password"
    )

    assert result.success is False
    assert events == []


def test_gmail_verification_and_gui_commit_are_separate():
    import pytest
    calls = []
    backend = SimpleNamespace(test_imap_credentials=lambda *args: True,
                              install_prepared_imap=lambda prepared: calls.append(prepared))
    controller = controllers.GmailConnectionController()
    verification = controller.test_imap(backend, "user@example.test", "fake app password")
    assert calls == []
    from core.gmail.imap_credentials import ImapSaveRequest, PreparedImapSave
    from pathlib import Path
    prepared = PreparedImapSave(ImapSaveRequest(Path("unused.enc"), "user@example.test", "fake app password"))
    controller.save_verified_imap(backend, prepared)
    assert calls == [prepared]
    with pytest.raises(ValueError):
        controller.prepare_verified_imap(prepared.request, controllers.GmailOperationResult(False,"failed"))
    assert len(calls) == 1


def test_gmail_storage_failure_keeps_prior_backend_credentials(qapp, monkeypatch, tmp_path):
    import pytest
    import core.gmail.gmail_backend as module
    import core.gmail.imap_credentials as storage
    backend = module.GmailBackend()
    backend._imap_email, backend._imap_password = "prior@example.test", "prior password"
    backend._imap_creds_path = tmp_path / "test.enc"
    def fail(*args, **kwargs): raise OSError("test storage unavailable")
    monkeypatch.setattr(storage, "encrypt_user_data", fail)
    request = backend.begin_imap_save("replacement@example.test", "replacement password")
    with pytest.raises(OSError, match="test storage unavailable"):
        storage.persist_imap_credentials(request)
    # The GUI step the controller would take after a worker failure is never reached;
    # even if a stale or blank prepared object reached it, nothing is published.
    prepared = storage.PreparedImapSave(request)
    assert backend.install_prepared_imap(prepared) is False
    assert not backend._imap_creds_path.exists()
    assert backend._imap_email == "prior@example.test"
    assert backend._imap_password == "prior password"
    backend.deleteLater()


def test_gmail_storage_failure_after_a_passed_login_is_its_own_result(qapp, monkeypatch, tmp_path):
    import core.gmail.gmail_backend as module
    import core.gmail.imap_credentials as storage
    backend = module.GmailBackend()
    backend._imap_creds_path = tmp_path / "test.enc"
    backend.test_imap_credentials = lambda email, password: True
    def fail(*args, **kwargs): raise RuntimeError("Secret Service credential key unavailable")
    monkeypatch.setattr(storage, "encrypt_user_data", fail)
    controller = controllers.GmailConnectionController()
    request = backend.begin_imap_save("user@example.test", "fake app password")
    operation, prepared = controller.verify_and_prepare_imap(backend, request, "user@example.test", "fake app password")
    assert prepared is None and operation.success is False and operation.storage_unavailable is True
    assert operation.message.startswith("Gmail accepted the App Password") and "unchanged" in operation.message
    assert not backend._imap_creds_path.exists()
    backend.finish_imap_save(request)
    # Control: a refused login stays a login failure and never reaches storage.
    backend.test_imap_credentials = lambda email, password: False
    monkeypatch.setattr(storage, "encrypt_user_data", lambda *a, **k: (_ for _ in ()).throw(AssertionError("stored")))
    request = backend.begin_imap_save("user@example.test", "wrong password")
    operation, prepared = controller.verify_and_prepare_imap(backend, request, "user@example.test", "wrong password")
    assert prepared is None and operation == controllers.GmailOperationResult(False, "IMAP login failed")
    backend.finish_imap_save(request)
    backend.deleteLater()


def test_gmail_prepared_save_replaces_prior_backend_credentials_only_when_installed(qapp, monkeypatch, tmp_path):
    import core.gmail.gmail_backend as module
    import core.gmail.imap_credentials as storage
    if sys.platform.startswith("linux"):  # a test key, never the developer's own keyring (that has its own gate)
        from core import secret_service_key
        monkeypatch.setattr(secret_service_key, "user_key", lambda **kwargs: b"k" * 32)
    backend = module.GmailBackend()
    backend._imap_email, backend._imap_password = "prior@example.test", "prior password"
    backend._imap_creds_path = tmp_path / "test.enc"
    prepared = storage.persist_imap_credentials(backend.begin_imap_save("replacement@example.test", "replacement password"))
    assert backend._imap_email == "prior@example.test"        # committed on disk, not yet published
    assert backend.install_prepared_imap(prepared) is True
    assert (backend._imap_email, backend._imap_password) == ("replacement@example.test", "replacement password")
    backend.deleteLater()
