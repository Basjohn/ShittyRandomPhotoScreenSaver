"""The Gmail page's account (``Own`` in ``core/settings/widget_settings.py``): which way the widget signs in, the two ways'
own fields, and whether it is connected.

None of it is a setting. The one ``GmailBackend`` of the process keeps the way and the credentials; this shows them and
asks it. The network and the files are the workers'; what waits for the user is ended when the page goes
(``destroyed``). An address, a password or a token stands in no log."""
from __future__ import annotations

from collections.abc import Callable
import threading
from typing import TYPE_CHECKING
import weakref

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget
from shiboken6 import Shiboken

from core.account_setup.controllers import GmailConnectionController, GmailOperationResult
from core.logging.logger import get_logger
from core.threading.manager import ThreadManager
from ui.settings_outside_effects import with_outside_effect_note
from ui.styled_popup import StyledPopup
from ui.tabs.shared_styles import (
    STATUS_LABEL_STYLE, LinkNote, add_aligned_row, apply_shared_label_style, fit_nested_rows,
)
from ui.widgets import StyledComboBox
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from ui.tabs.spec_page import SpecPage

logger = get_logger(__name__)

SAVE_TEST_TIP = with_outside_effect_note("Check the email and App Password, then store them encrypted for this user.")
AUTHORIZE_TIP = with_outside_effect_note("Sign in to Gmail in your browser and store the access.")
SIGN_OUT_TIP = with_outside_effect_note("Remove the saved Gmail credentials.")
SIGN_OUT_MESSAGE = with_outside_effect_note("Remove Gmail credentials and sign out?", separator="\n\n")
_IMAP, _OAUTH = "IMAP (App Password)", "OAuth (Advanced)"


def _get_gmail_backend():
    try:
        from core.gmail.gmail_backend import GmailBackend
        return GmailBackend.instance()
    except Exception as exc:
        logger.error("[GMAIL_TAB] Failed to obtain GmailBackend: %s", exc)
        return None


def _show_if_changed(widget: QWidget, visible: bool) -> None:
    if widget.isHidden() == visible:
        widget.setVisible(visible)


def _info(rows: QVBoxLayout, label: QLabel) -> None:
    label.setWordWrap(True)
    apply_shared_label_style(label, "INFO_LABEL_STYLE")
    rows.addWidget(label)


class GmailAccount(QWidget):
    """Greyed until the backend has read what is stored."""

    def __init__(self) -> None:
        super().__init__()
        self._refresh_queued = self._signals_wired = self._cancel_wired = False
        self._bootstrap_id = self._save_generation = 0
        self.setEnabled(False)
        rows = fit_nested_rows(QVBoxLayout(self))
        _info(rows, QLabel("Shows recent Gmail messages. Choose a backend below to connect."))
        self.backends = StyledComboBox()
        self.backends.addItems([_IMAP, _OAUTH])
        self.backends.currentTextChanged.connect(self._choose_backend)
        line = self._line(rows, "Backend:")
        line.addWidget(self.backends)
        line.addStretch()
        self._imap_panel, self._oauth_panel = QWidget(), QWidget()
        self._add_imap(self._panel_rows(self._imap_panel))
        _info(self._panel_rows(self._oauth_panel), QLabel(
            "OAuth requires a Google Cloud project with gmail.metadata scope. "
            "This is a <b>restricted</b> scope — in Testing mode, tokens expire every 7 days."))
        rows.addWidget(self._imap_panel)
        rows.addWidget(self._oauth_panel)
        self.status = QLabel("Gmail status loading...")
        self.status.setStyleSheet(STATUS_LABEL_STYLE)
        self.status.setMinimumWidth(180)
        self.authorize = self._button("Authorize", AUTHORIZE_TIP, self._authorize)
        self.sign_out = self._button("Sign Out", SIGN_OUT_TIP, self._sign_out)
        line = self._line(rows, "Account:")
        for widget in (self.status, self.authorize, self.sign_out):
            line.addWidget(widget)
        line.addStretch()
        self._show_panel(use_backend=False)
        _show_if_changed(self.authorize, False)
        _show_if_changed(self.sign_out, False)
        self.refresh_soon()

    @staticmethod
    def _line(rows: QVBoxLayout, label: str) -> QHBoxLayout:
        return add_aligned_row(rows, label, wrap=True)[0]

    @staticmethod
    def _panel_rows(panel: QWidget) -> QVBoxLayout:
        rows = QVBoxLayout(panel)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        return rows

    @staticmethod
    def _button(words: str, tooltip: str, pressed: Callable[[], None]) -> OutlinedButton:
        button = OutlinedButton(words, role="standard")
        button.setToolTip(tooltip)
        button.clicked.connect(lambda: pressed())
        return button

    def _add_imap(self, rows: QVBoxLayout) -> None:
        note = LinkNote(
            "Enter your Gmail address and an <b>App Password</b>.<br>"
            "Create one at <a href='https://myaccount.google.com/apppasswords'>"
            "myaccount.google.com/apppasswords</a> (requires 2-Step Verification).")
        note.setOpenExternalLinks(True)
        _info(rows, note)
        self.email, self.password = QLineEdit(), QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.save = self._button("Save && Test", SAVE_TEST_TIP, self._save)
        for label, field, example, beside in (("Email:", self.email, "you@gmail.com", None),
                                              ("App Password:", self.password, "xxxx xxxx xxxx xxxx", self.save)):
            field.setPlaceholderText(example)
            field.setMinimumWidth(260)
            line = self._line(rows, label)
            line.addWidget(field)
            if beside is not None:
                line.addWidget(beside)
            line.addStretch()

    def refresh_soon(self) -> None:
        """Ask what is stored a moment later, once: a page that opens must not wait for it."""
        if self._refresh_queued:
            return
        self._refresh_queued = True

        def _run() -> None:
            self._refresh_queued = False
            self._begin_bootstrap()

        _run._srpss_timer_owner = self
        ThreadManager.single_shot(250, _run)

    def _set_loading(self, loading: bool) -> None:
        self.setEnabled(not loading)
        if loading:
            self.status.setText("Gmail status loading...")

    def _begin_bootstrap(self) -> None:
        """Start or join the process-wide detached Gmail bootstrap."""

        backend = _get_gmail_backend()
        if backend is None:
            self._refresh()
            return
        if backend.is_initialized:
            self._set_loading(False)
            self._refresh()
            return

        self._set_loading(True)
        self._bootstrap_id = request_id = self._bootstrap_id + 1
        owner_ref = weakref.ref(self)

        def _ready(success: bool) -> None:
            owner = owner_ref()
            if owner is None or not Shiboken.isValid(owner):
                return
            if owner._bootstrap_id != request_id:
                return
            owner._set_loading(False)
            if success:
                owner._refresh()
                return
            owner.status.setText("Gmail unavailable")

        try:
            manager = backend.get_bootstrap_thread_manager()
            if not backend.ensure_initialized(manager, _ready):
                _ready(False)
        except Exception as exc:
            logger.warning("[GMAIL_TAB] Failed to submit backend bootstrap: %s", exc)
            _ready(False)

    def _refresh(self) -> None:
        """Show what the backend says of itself."""
        backend = _get_gmail_backend()
        if backend is None:
            self._show_panel(use_backend=False)
            self.status.setText("Gmail unavailable")
            self.authorize.setEnabled(False)
            self.sign_out.setEnabled(False)
            _show_if_changed(self.sign_out, False)
            return
        if not backend.is_initialized:
            self._set_loading(True)
            return
        from core.gmail.gmail_backend import GmailBackendMode
        self._set_loading(False)
        is_imap = backend.mode == GmailBackendMode.IMAP
        with QSignalBlocker(self.backends):
            self.backends.setCurrentText(_IMAP if is_imap else _OAUTH)
        if not self.email.text() and backend._imap_email:
            self.email.setText(backend._imap_email)
        self._show_panel()
        self.status.setText(backend.status_text)
        signed_in = backend.is_authenticated
        _show_if_changed(self.authorize, not (signed_in or is_imap))
        self.authorize.setEnabled(True)
        _show_if_changed(self.sign_out, signed_in)
        self.sign_out.setEnabled(True)

    def _show_panel(self, *, use_backend: bool = True) -> None:
        """The fields of the way the backend goes; without one, of the way the box says."""
        backend = _get_gmail_backend() if use_backend else None
        is_imap = self.backends.currentText() == _IMAP
        if backend is not None:
            from core.gmail.gmail_backend import GmailBackendMode
            is_imap = backend.mode == GmailBackendMode.IMAP
        _show_if_changed(self._oauth_panel, not is_imap)
        _show_if_changed(self._imap_panel, is_imap)

    def _authorize(self) -> None:
        """Start the OAuth flow. Non-blocking — uses internal threaded HTTP server."""
        backend = _get_gmail_backend()
        if backend is None:
            StyledPopup.show_warning(self, "Gmail", "Gmail backend unavailable.")
            return
        if not backend.is_initialized:
            self._begin_bootstrap()
            return

        mgr = backend.oauth_manager
        if mgr is None:
            StyledPopup.show_warning(self, "Gmail", "OAuth subsystem unavailable.")
            return

        self._cancel_with_the_page(mgr)

        if not self._signals_wired:
            owner_ref = weakref.ref(self)

            def _refresh_owner() -> None:
                owner = owner_ref()
                if owner is not None and Shiboken.isValid(owner):
                    owner._refresh()

            def _fail_owner(message: str) -> None:
                owner = owner_ref()
                if owner is not None and Shiboken.isValid(owner):
                    owner._auth_failed(message)

            try:
                backend.auth_state_changed.connect(_refresh_owner)
                mgr.auth_failed.connect(_fail_owner)
            except Exception as exc:
                logger.warning("[GMAIL_TAB] Signal wiring failed: %s", exc)
            self._signals_wired = True

        self.authorize.setEnabled(False)
        self.status.setText("Checking OAuth credentials...")
        owner_ref = weakref.ref(self)

        def _after_refresh(success: bool) -> None:
            owner = owner_ref()
            if owner is None or not Shiboken.isValid(owner):
                return
            if not success:
                owner.authorize.setEnabled(True)
                owner.status.setText("OAuth credential check failed")
                return
            owner._continue_authorize(backend, mgr)

        try:
            backend.reload_oauth_client_config(
                backend.get_bootstrap_thread_manager(),
                _after_refresh,
            )
        except Exception as exc:
            logger.warning("[GMAIL_TAB] Failed to refresh OAuth config: %s", exc)
            _after_refresh(False)

    def _continue_authorize(self, backend, mgr) -> None:
        from core.windows.secure_url_launcher import (
            SIGN_IN_NEEDS_USER_DESKTOP, on_secure_desktop, open_folder, open_url)

        if not mgr.client_id:
            app_data = backend.app_data_path
            popup = StyledPopup(
                self,
                "OAuth Credentials Required",
                "client_secrets.json is missing.\n\n"
                "Google requires you to create OAuth credentials in the Cloud Console, "
                "download the JSON, and place it in your SRPSS app data folder.\n\n"
                f"Step 1 \u2014 Open Google Cloud Console and create OAuth 2.0 credentials.\n"
                f"Step 2 \u2014 Download client_secrets.json.\n"
                f"Step 3 \u2014 Place it here: {app_data}",
                icon_type="warning",
                buttons=[
                    ("Open Google Console", "console"),
                    ("Open App Data", "folder"),
                    ("Retry", "retry"),
                    ("Cancel", "cancel"),
                ],
            )
            popup.exec()
            result = popup.result_value
            if result == "console":
                open_url("https://console.cloud.google.com/apis/credentials", prefer_direct=True, source="gmail_settings")
            elif result == "folder":
                message = open_folder(app_data)
                if message:
                    StyledPopup.show_info(self, "Open Folder", message)
            elif result == "retry":
                self._authorize()
            else:
                self._refresh()
            return

        if on_secure_desktop():
            self._refresh()
            self.status.setText(SIGN_IN_NEEDS_USER_DESKTOP)
            return
        self.authorize.setEnabled(False)
        self.status.setText("Browser opened — complete sign-in...")

        result = self._connection().start_oauth(backend)
        if not result.success:
            self._refresh()

    def _cancel_with_the_page(self, manager) -> None:
        """Cancel the local callback listener when its Settings owner is destroyed."""
        if self._cancel_wired:
            return
        try:
            self.destroyed.connect(
                lambda _obj=None, m=manager: m.cancel_auth_flow()
            )
            self._cancel_wired = True
        except Exception as exc:
            logger.debug("[GMAIL_TAB] Failed to attach OAuth lifecycle cleanup: %s", exc)

    def _auth_failed(self, message: str) -> None:
        """Handle auth failure — re-enable button and show error."""
        logger.warning("[GMAIL_TAB] Auth failed: %s", message)
        self.authorize.setEnabled(True)
        self.status.setText("Sign-in failed")
        StyledPopup.show_warning(self, "Gmail Sign-In", message or "Authorization failed.")

    def _connection(self) -> GmailConnectionController:
        return GmailConnectionController(lambda result: self.status.setText(result.message))

    def _sign_out(self) -> None:
        """Revoke and clear credentials for the active backend."""
        backend = _get_gmail_backend()
        if backend is None:
            return
        if not backend.is_initialized:
            self._begin_bootstrap()
            return
        if not StyledPopup.question(self, "Sign Out of Gmail", SIGN_OUT_MESSAGE):
            return
        try:
            self._connection().sign_out(backend)
        except Exception as exc:
            logger.warning("[GMAIL_TAB] Sign-out failed: %s", exc)
            StyledPopup.show_warning(self, "Gmail", "Saved credentials could not be removed. Please retry Sign Out.")
        self._refresh()

    def _choose_backend(self, mode_text: str) -> None:
        """Handle backend mode combo box change."""
        from core.gmail.gmail_backend import GmailBackendMode
        backend = _get_gmail_backend()
        if backend is None:
            return
        if not backend.is_initialized:
            self._begin_bootstrap()
            return
        self._connection().select_backend(
            backend,
            GmailBackendMode.IMAP if mode_text == _IMAP else GmailBackendMode.OAUTH,
        )
        self._refresh()

    def _save(self) -> None:
        """Test IMAP credentials off the UI thread, then save them on success."""
        backend = _get_gmail_backend()
        if backend is None:
            return
        if not backend.is_initialized:
            self._begin_bootstrap()
            return
        email_addr = self.email.text().strip()
        app_pw = self.password.text().strip()
        if not email_addr or not app_pw:
            StyledPopup.show_warning(self, "Gmail IMAP", "Email and App Password are both required.")
            return

        self.status.setText("Testing connection...")
        self.save.setEnabled(False)

        self._save_generation = generation = self._save_generation + 1
        lifetime = threading.Event()
        request = backend.begin_imap_save(email_addr, app_pw, lifetime=lifetime)
        request_ref = weakref.ref(request)
        backend_ref = weakref.ref(backend)

        def cancel_request(*_args):
            pending = request_ref()
            if pending is not None:
                owner = backend_ref()
                if owner is not None and Shiboken.isValid(owner):
                    owner.finish_imap_save(pending)
                else:
                    pending.cancel()
        self.destroyed.connect(cancel_request)

        def _test_credentials():
            return GmailConnectionController().verify_and_prepare_imap(backend, request, email_addr, app_pw)

        def _finish(result) -> None:
            def _apply_result() -> None:
                from core.gmail.imap_credentials import PreparedImapSave
                # Publication needs no widget: once the worker committed the file the
                # credential is the user's saved one, even if this page is gone.
                bundle = getattr(result, "result", None) if getattr(result, "success", False) else None
                operation, prepared = bundle if isinstance(bundle, tuple) and len(bundle) == 2 else (None, None)
                published = False
                was_cancelled = not request.current()  # before finish_imap_save sets it for failures too
                if isinstance(prepared, PreparedImapSave):
                    try:
                        published = bool(GmailConnectionController().save_verified_imap(backend, prepared))
                    except Exception as exc:
                        logger.warning("[GMAIL_TAB] IMAP publication failed (%s)", type(exc).__name__)
                else:
                    backend.finish_imap_save(request)
                tab_alive = Shiboken.isValid(self)
                if tab_alive:
                    try:
                        self.destroyed.disconnect(cancel_request)
                    except (RuntimeError, TypeError):
                        pass
                # A newer Save press owns the button and status; an old one stays silent.
                if not tab_alive or self._save_generation != generation:
                    return
                # Every exit of this request re-enables Save and says what happened.
                self.save.setEnabled(True)
                if published:
                    self.status.setText(operation.message)
                    StyledPopup.show_success(self, "Gmail IMAP", "Connection successful!")
                elif isinstance(prepared, PreparedImapSave):
                    self.status.setText("Save was cancelled; the saved Gmail connection is unchanged.")
                elif not getattr(result, "success", False):
                    if was_cancelled:
                        self.status.setText("Save was cancelled; the saved Gmail connection is unchanged.")
                        return
                    self.status.setText("Gmail verification or encrypted storage failed; saved connection was left unchanged.")
                    StyledPopup.show_warning(self, "Gmail IMAP", "Could not verify and store the connection securely. Please try again.")
                elif isinstance(operation, GmailOperationResult) and operation.storage_unavailable:
                    self.status.setText(operation.message)
                    StyledPopup.show_warning(self, "Gmail IMAP", operation.message)
                elif not (isinstance(operation, GmailOperationResult) and operation.success):
                    self.status.setText("IMAP login failed")
                    StyledPopup.show_warning(
                        self, "Gmail IMAP",
                        "Login failed. Check your email and app password.\n\n"
                        "Make sure:\n"
                        "  - 2-Step Verification is enabled on your Google account\n"
                        "  - You generated an App Password at myaccount.google.com/apppasswords\n"
                        "  - You entered the 16-character app password (not your regular password)"
                    )
                if published:
                    self._refresh()

            ThreadManager.run_on_ui_thread(_apply_result)

        try:
            manager = ThreadManager.require_app_shared()
            manager.submit_io_task(
                _test_credentials,
                task_id=f"gmail_imap_save_test_{generation}",
                callback=_finish,
            )
        except Exception as exc:
            backend.finish_imap_save(request)
            try:
                self.destroyed.disconnect(cancel_request)
            except (RuntimeError, TypeError):
                pass
            logger.warning("[GMAIL_TAB] Failed to submit IMAP test task: %s", exc)
            self.save.setEnabled(True)
            self.status.setText("IMAP test could not start")
            StyledPopup.show_warning(self, "Gmail IMAP", "Could not start IMAP connection test.")


def add_account(page: "SpecPage", rows: QVBoxLayout, _control: None) -> Callable[[], None]:
    account = GmailAccount()
    rows.addWidget(account)
    page._tab.gmail_authorize_btn = account.authorize       # where a click on a card without an account leads
    return account.refresh_soon


__all__ = ["GmailAccount", "SIGN_OUT_MESSAGE", "add_account"]
