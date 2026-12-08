"""Reusable account setup operations with presentation supplied by callbacks.

These controllers deliberately do not own a QWidget, a thread manager, or any
credential persistence.  Steam credentials stay with ``core.steam.credentials``
and Gmail credentials stay with ``GmailBackend``'s DPAPI-backed owners.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from core.settings.storage_paths import ProfileRef
from core.steam.backend import validate_connection
from core.steam.credentials import (
    SteamCredentialPayload,
    disconnect_account,
    get_storage_status,
    normalize_api_key,
    save_credentials,
    validate_credential_input,
)
from core.steam.models import SteamResultStatus


@dataclass(frozen=True)
class SteamConnectionStatus:
    message: str
    state: str
    identity_ready: bool
    key_ready: bool
    feedback: str | None = None
    feedback_success: bool = False
    storage_checked: bool = True


@dataclass(frozen=True)
class GmailOperationResult:
    success: bool
    message: str
    #: Gmail accepted the credentials but this system could not store them securely (never a login failure).
    storage_unavailable: bool = False


def storage_unavailable_message(accepted: str) -> str:
    """What the user reads when a service accepted the credentials (``accepted``: "Gmail accepted the App
    Password") but this system could not store them securely: never worded as the service refusing them."""
    import sys

    if sys.platform.startswith("linux"):
        return (f"{accepted}, but it could not be stored: this system has no unlocked login keyring. "
                "Unlock or create your login keyring, then save again. The saved connection is unchanged.")
    return f"{accepted}, but Windows could not store it securely. The saved connection is unchanged. Please try again."


class SteamConnectionController:
    """Run the Steam connection operations shared by Settings and Guided Setup."""

    def __init__(
        self,
        on_status: Callable[[SteamConnectionStatus], None] | None = None,
        *,
        storage_status_reader: Callable[[], object] | None = None,
        profile: ProfileRef = None,
    ) -> None:
        self._on_status = on_status or (lambda _status: None)
        self._profile = profile
        self._storage_status_reader = storage_status_reader or (
            lambda: get_storage_status(profile=profile)
        )

    def inspect_saved_connection(
        self, pending_profile_identifier: str | None, *, explicit: bool = False
    ) -> SteamConnectionStatus:
        """Inspect DPAPI metadata only; this never decrypts or contacts Steam."""
        storage = self._storage_status_reader()
        if storage.storage_available is None and storage.has_credentials:
            status = SteamConnectionStatus(storage.message, "pending", True, True,
                                           storage_checked=False)
        elif storage.storage_available and storage.has_credentials:
            status = SteamConnectionStatus(
                "Saved Steam Identity and API Key Are Available.", "connected", True, True,
                "Connected Successfully" if explicit else None, explicit,
            )
        elif pending_profile_identifier:
            status = SteamConnectionStatus(
                "Steam ID is linked. Add your Web API key to finish connecting.",
                "pending", True, False,
                "Reconnection Needed" if explicit else None,
            )
        else:
            status = SteamConnectionStatus(
                storage.message, "warning", False, False,
                "Reconnection Needed" if explicit else None,
            )
        self._on_status(status)
        return status

    def validate_input(self, api_key: str | None, profile_identifier: str | None):
        """Normalize and validate a user-entered key without retaining it."""
        normalized = normalize_api_key(api_key)
        return normalized, validate_credential_input(normalized, profile_identifier)

    def test_and_save_credentials(
        self, api_key: str | None, profile_identifier: str | None, *, is_current=lambda: True,
    ) -> SteamConnectionStatus:
        """Test an entered key, then delegate accepted persistence to the DPAPI owner."""
        normalized, validation = self.validate_input(api_key, profile_identifier)
        if not validation.can_test:
            status = SteamConnectionStatus(validation.message, "warning", bool(profile_identifier), False)
            self._on_status(status)
            return status
        if not is_current():
            return SteamConnectionStatus("Connection setup was closed.", "cancelled", False, False)
        result = validate_connection(api_key=normalized, steamid=profile_identifier)
        if result.status != SteamResultStatus.SUCCESS:
            status = SteamConnectionStatus(
                "Steam did not accept this API key and identity pair. Your saved connection was left unchanged.",
                "error", True, False,
            )
            self._on_status(status)
            return status
        if not is_current():
            return SteamConnectionStatus("Connection setup was closed.", "cancelled", False, False)
        try:
            save_credentials(
                SteamCredentialPayload(api_key=normalized, profile_identifier=profile_identifier),
                profile=self._profile,
            )
        except Exception as exc:  # protection or storage refused after Steam accepted the pair: say which step failed
            from core.logging.logger import get_logger

            get_logger(__name__).warning("[STEAM] Credentials verified; secure storage unavailable (%s)",
                                         type(exc).__name__)
            status = SteamConnectionStatus(storage_unavailable_message("Steam accepted the API key"), "error", True,
                                           False)
            self._on_status(status)
            return status
        status = SteamConnectionStatus(
            "Steam identity and API key were verified and stored securely.", "connected", True, True,
        )
        self._on_status(status)
        return status

    def disconnect(self) -> SteamConnectionStatus:
        """Delegate encrypted credential and account-private cache removal to its owner."""
        disconnect_account(profile=self._profile)
        status = SteamConnectionStatus("Steam is disconnected.", "warning", False, False)
        self._on_status(status)
        return status

    def begin_identity_link(self):
        """Create the existing bounded OpenID session only on an explicit action."""
        from core.steam.openid import SteamOpenIdLinkSession
        session = SteamOpenIdLinkSession()
        return session, session.start()


class GmailConnectionController:
    """Run Gmail backend operations without taking ownership of its credentials."""

    def __init__(self, on_status: Callable[[GmailOperationResult], None] | None = None) -> None:
        self._on_status = on_status or (lambda _result: None)

    def select_backend(self, backend, mode) -> GmailOperationResult:
        backend.mode = mode
        result = GmailOperationResult(True, backend.status_text)
        self._on_status(result)
        return result

    def test_imap(self, backend, email_address: str, app_password: str) -> GmailOperationResult:
        """Worker operation: verify TLS credentials without replacing backend state."""
        email = email_address.strip()
        password = app_password.strip()
        if not email or not password:
            result = GmailOperationResult(False, "Email and App Password are both required.")
        elif backend.test_imap_credentials(email, password):
            result = GmailOperationResult(True, f"Connected (IMAP: {email})")
        else:
            result = GmailOperationResult(False, "IMAP login failed")
        self._on_status(result)
        return result

    def verify_and_prepare_imap(self, backend, request, email_address: str, app_password: str):
        """Worker operation for both Save paths: verify, then encrypt and store. Returns ``(operation, prepared)``;
        ``prepared`` is None unless stored. A storage failure after a passed login is its own result
        (``storage_unavailable``), never reported as Gmail refusing the credentials."""
        from core.gmail.imap_credentials import CredentialStorageUnavailable

        operation = self.test_imap(backend, email_address, app_password)
        if not operation.success:
            return operation, None
        try:
            return operation, self.prepare_verified_imap(request, operation)
        except CredentialStorageUnavailable as exc:
            from core.logging.logger import get_logger

            get_logger(__name__).warning("[GMAIL] IMAP login passed; secure storage unavailable (%s)", exc)
            result = GmailOperationResult(False, storage_unavailable_message("Gmail accepted the App Password"),
                                          storage_unavailable=True)
            self._on_status(result)
            return result, None

    def prepare_verified_imap(self, request, verification):
        """Worker-only encryption/persistence after successful network verification."""
        if not isinstance(verification, GmailOperationResult) or not verification.success:
            raise ValueError("Gmail credentials must pass verification before replacement")
        from core.gmail.imap_credentials import persist_imap_credentials
        return persist_imap_credentials(request)

    def save_verified_imap(self, backend, prepared):
        """GUI-owner publication only; no filesystem, crypto or bus work."""
        return backend.install_prepared_imap(prepared)

    def sign_out(self, backend) -> GmailOperationResult:
        backend.sign_out()
        result = GmailOperationResult(True, backend.status_text)
        self._on_status(result)
        return result

    def start_oauth(self, backend) -> GmailOperationResult:
        """Start the backend-owned OAuth flow after its caller has refreshed configuration."""
        started = bool(backend.start_oauth_flow())
        result = GmailOperationResult(started, "Browser opened — complete sign-in..." if started else backend.status_text)
        self._on_status(result)
        return result
