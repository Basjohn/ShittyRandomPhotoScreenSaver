"""Gmail widget section for widgets tab.

Extracted UI building, settings loading/saving for the Gmail overlay widget.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING
import weakref
import threading

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel,
    QSpinBox, QGroupBox, QCheckBox, QLineEdit,
    QSlider, QWidget, QGridLayout,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from shiboken6 import Shiboken

from core.account_setup.controllers import GmailConnectionController, GmailOperationResult
from core.logging.logger import get_logger
from core.settings.widget_capacity_policy import (
    LIST_WIDGET_MAX_CAPACITY,
    LIST_WIDGET_MIN_CAPACITY,
    clamp_list_capacity,
)
from rendering.widget_descriptors import GMAIL_SIGNAL_BLOCK_ATTRS, get_widget_position_option_labels
from core.audio.sound_paths import default_notification_sound_path
from core.threading.manager import ThreadManager
from ui.settings_outside_effects import with_outside_effect_note
from ui.styled_popup import ColorSwatchButton, StyledPopup
from ui.tabs import shared_styles
from ui.tabs.shared_styles import (
    STATUS_LABEL_STYLE,
    add_swatch_label,
    style_group_box,
    add_aligned_row,
    create_inline_label,
    build_bucket_toggle,
    finalize_bucket_body as _finalize_bucket_body,
)
from ui.widgets import StyledComboBox
from ui.widgets.outlined_button import OutlinedButton
from ui.tabs.widget_surface_material_row import add_surface_material_row

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab

logger = get_logger(__name__)

GMAIL_SAVE_TEST_TIP = with_outside_effect_note("Check the email and App Password, then store them encrypted for this user.")
GMAIL_AUTHORIZE_TIP = with_outside_effect_note("Sign in to Gmail in your browser and store the access.")
GMAIL_SIGN_OUT_TIP = with_outside_effect_note("Remove the saved Gmail credentials.")
GMAIL_SIGN_OUT_MESSAGE = with_outside_effect_note(
    "Remove Gmail credentials and sign out?", separator="\n\n",
)

LABEL_WIDTH = 140
_MISSING_DEFAULT = object()

_GMAIL_DATE_MODE_TO_TEXT = {
    "relative": "Relative",
    "numeric": "Numerical",
    "words": "Words",
}
_GMAIL_DATE_MODE_COMPAT_ALIASES = {"numerical": "numeric"}
_GMAIL_DATE_TEXT_TO_MODE = {value: key for key, value in _GMAIL_DATE_MODE_TO_TEXT.items()}


def _gmail_date_mode_text(tab: WidgetsTab, raw_value) -> str:
    """Project persisted date-mode state into the fixed UI enum.

    Malformed persisted/migration input repairs from the canonical Gmail setting.
    The UI representation itself never chooses a product default.
    """
    canonical = tab._default_str("gmail", "date_display_mode").strip().lower()
    canonical = _GMAIL_DATE_MODE_COMPAT_ALIASES.get(canonical, canonical)
    if canonical not in _GMAIL_DATE_MODE_TO_TEXT:
        raise ValueError(
            f"Unsupported canonical Gmail date_display_mode: {canonical!r}"
        )
    value = str(raw_value).strip().lower() if raw_value is not None else canonical
    value = _GMAIL_DATE_MODE_COMPAT_ALIASES.get(value, value)
    if value not in _GMAIL_DATE_MODE_TO_TEXT:
        value = canonical
    return _GMAIL_DATE_MODE_TO_TEXT[value]


def _gmail_date_mode_value(tab: WidgetsTab) -> str:
    """Return the persisted enum for the current fixed Gmail date-mode combo."""
    text = tab.gmail_date_display_mode.currentText()
    try:
        return _GMAIL_DATE_TEXT_TO_MODE[text]
    except KeyError as exc:
        raise ValueError(f"Unsupported Gmail date-mode UI value: {text!r}") from exc


def _set_visible_if_changed(widget: QWidget | None, visible: bool) -> None:
    if widget is not None and (not widget.isHidden()) != bool(visible):
        widget.setVisible(bool(visible))


def _gmail_default(tab: WidgetsTab, key: str):
    value = tab._widget_default('gmail', key)
    if value is _MISSING_DEFAULT:
        raise KeyError(f"Missing Gmail default: {key}")
    return value


@contextmanager
def _block_gmail_setting_signals(tab: WidgetsTab):
    blockers = []
    for attr_name in GMAIL_SIGNAL_BLOCK_ATTRS:
        widget = getattr(tab, attr_name, None)
        if widget is not None and hasattr(widget, "blockSignals"):
            widget.blockSignals(True)
            blockers.append(widget)
    try:
        yield
    finally:
        for widget in blockers:
            try:
                widget.blockSignals(False)
            except Exception as exc:
                logger.debug("[GMAIL_TAB] Failed to unblock signal: %s", exc)


def _update_gmail_enabled_visibility(tab: WidgetsTab) -> None:
    """Show/hide all Gmail controls based on gmail_enabled checkbox."""
    enabled = getattr(tab, 'gmail_enabled', None) and tab.gmail_enabled.isChecked()
    container = getattr(tab, '_gmail_controls_container', None)
    _set_visible_if_changed(container, bool(enabled))


def _update_gmail_text_balance_label(tab: WidgetsTab) -> None:
    ratio = int(tab.gmail_sender_subject_ratio.value())
    tab.gmail_sender_subject_ratio_label.setText(
        f"Sender {ratio}% / Subject {100 - ratio}%"
    )


def _aligned_row(parent: QVBoxLayout, label_text: str) -> QHBoxLayout:
    row, _ = add_aligned_row(parent, label_text, label_width=LABEL_WIDTH, wrap=True)
    return row


def _swatch_row(parent: QVBoxLayout, label_text: str) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 8, 0, 8)
    row.setSpacing(12)
    add_swatch_label(row, label_text, LABEL_WIDTH)
    content = QHBoxLayout()
    content.setContentsMargins(0, 0, 0, 0)
    content.setSpacing(12)
    row.addLayout(content, 1)
    parent.addLayout(row)
    return content


def _get_gmail_oauth_manager():
    """Lazy-import singleton accessor for GmailOAuthManager (avoids early import cost)."""
    try:
        backend = _get_gmail_backend()
        return backend.oauth_manager if backend is not None else None
    except Exception as exc:
        logger.error("[GMAIL_TAB] Failed to obtain GmailOAuthManager: %s", exc)
        return None


def _get_gmail_backend():
    """Lazy-import singleton accessor for GmailBackend."""
    try:
        from core.gmail.gmail_backend import GmailBackend
        return GmailBackend.instance()
    except Exception as exc:
        logger.error("[GMAIL_TAB] Failed to obtain GmailBackend: %s", exc)
        return None


def _get_gmail_thread_manager(tab: WidgetsTab) -> ThreadManager:
    """The app-shared manager: the runtime's, or Settings' own in a CONFIG session."""
    return ThreadManager.require_app_shared()


def _get_gmail_bootstrap_thread_manager(tab: WidgetsTab, backend) -> ThreadManager:
    """Use process-lifetime ownership for process-singleton Gmail preparation."""

    getter = getattr(backend, "get_bootstrap_thread_manager", None)
    if callable(getter):
        return getter()
    return _get_gmail_thread_manager(tab)


def _is_imap_selected_in_combo(tab: WidgetsTab) -> bool:
    combo = getattr(tab, "gmail_backend_combo", None)
    if combo is not None and hasattr(combo, "currentText"):
        try:
            return combo.currentText() == "IMAP (App Password)"
        except Exception:
            return True
    return True


def _sync_backend_combo_from_backend(tab: WidgetsTab, backend) -> None:
    combo = getattr(tab, 'gmail_backend_combo', None)
    if backend is None or combo is None:
        return
    try:
        from core.gmail.gmail_backend import GmailBackendMode
        target_index = 0 if backend.mode == GmailBackendMode.IMAP else 1
        if combo.currentIndex() != target_index:
            blocked = combo.blockSignals(True)
            try:
                combo.setCurrentIndex(target_index)
            finally:
                combo.blockSignals(blocked)
    except Exception:
        logger.debug("[GMAIL_TAB] Failed to sync backend combo", exc_info=True)


def _queue_gmail_auth_refresh(tab: WidgetsTab) -> None:
    if getattr(tab, "_gmail_auth_refresh_queued", False):
        return
    tab._gmail_auth_refresh_queued = True

    def _run() -> None:
        tab._gmail_auth_refresh_queued = False
        _begin_gmail_backend_bootstrap(tab)

    _run._srpss_timer_owner = tab
    _run._srpss_runtime_generation = getattr(tab, "_runtime_generation", None)
    ThreadManager.single_shot(250, _run)


def _set_gmail_backend_loading(tab: WidgetsTab, loading: bool) -> None:
    body = getattr(tab, "_gmail_backend_body", None)
    if body is not None:
        body.setEnabled(not loading)
    status_label = getattr(tab, "gmail_auth_status", None)
    if loading and status_label is not None:
        status_label.setText("Gmail status loading...")


def _begin_gmail_backend_bootstrap(tab: WidgetsTab) -> None:
    """Start or join the process-wide detached Gmail bootstrap."""

    backend = _get_gmail_backend()
    if backend is None:
        _refresh_gmail_auth_state(tab)
        return
    if getattr(backend, "is_initialized", True):
        _set_gmail_backend_loading(tab, False)
        _refresh_gmail_auth_state(tab)
        return

    _set_gmail_backend_loading(tab, True)
    request_id = int(getattr(tab, "_gmail_backend_bootstrap_request_id", 0)) + 1
    tab._gmail_backend_bootstrap_request_id = request_id
    owner_ref = weakref.ref(tab)

    def _ready(success: bool) -> None:
        owner = owner_ref()
        if owner is None or not Shiboken.isValid(owner):
            return
        if getattr(owner, "_gmail_backend_bootstrap_request_id", None) != request_id:
            return
        _set_gmail_backend_loading(owner, False)
        if success:
            _refresh_gmail_auth_state(owner)
            return
        status_label = getattr(owner, "gmail_auth_status", None)
        if status_label is not None:
            status_label.setText("Gmail unavailable")

    try:
        manager = _get_gmail_bootstrap_thread_manager(tab, backend)
        if not backend.ensure_initialized(manager, _ready):
            _ready(False)
    except Exception as exc:
        logger.warning("[GMAIL_TAB] Failed to submit backend bootstrap: %s", exc)
        _ready(False)


def _refresh_gmail_auth_state(tab: WidgetsTab) -> None:
    """Update the auth status label and button visibility based on credential state."""
    status_label = getattr(tab, 'gmail_auth_status', None)
    auth_btn = getattr(tab, 'gmail_authorize_btn', None)
    out_btn = getattr(tab, 'gmail_sign_out_btn', None)
    if status_label is None or auth_btn is None or out_btn is None:
        return

    backend = _get_gmail_backend()
    if backend is None:
        _update_backend_panels(tab, use_backend=False)
        status_label.setText("Gmail unavailable")
        auth_btn.setEnabled(False)
        out_btn.setEnabled(False)
        _set_visible_if_changed(out_btn, False)
        return
    if not getattr(backend, "is_initialized", True):
        _set_gmail_backend_loading(tab, True)
        return
    _set_gmail_backend_loading(tab, False)
    _sync_backend_combo_from_backend(tab, backend)
    imap_email = getattr(tab, "gmail_imap_email", None)
    if imap_email is not None and not imap_email.text() and getattr(backend, "_imap_email", None):
        imap_email.setText(backend._imap_email)

    # Update mode-specific panel visibility
    _update_backend_panels(tab, use_backend=True)

    status_label.setText(backend.status_text)

    if backend.is_authenticated:
        _set_visible_if_changed(auth_btn, False)
        _set_visible_if_changed(out_btn, True)
        out_btn.setEnabled(True)
    else:
        from core.gmail.gmail_backend import GmailBackendMode
        if backend.mode == GmailBackendMode.IMAP:
            _set_visible_if_changed(auth_btn, False)
        else:
            _set_visible_if_changed(auth_btn, True)
            auth_btn.setEnabled(True)
        _set_visible_if_changed(out_btn, False)


def _apply_gmail_connection_result(tab: WidgetsTab, result: GmailOperationResult) -> None:
    """Project reusable connection-controller status into this tab only."""
    status_label = getattr(tab, "gmail_auth_status", None)
    if status_label is not None:
        status_label.setText(result.message)


def _gmail_connection_controller(tab: WidgetsTab) -> GmailConnectionController:
    return GmailConnectionController(lambda result: _apply_gmail_connection_result(tab, result))


def _update_backend_panels(tab: WidgetsTab, *, use_backend: bool = True) -> None:
    """Show/hide OAuth vs IMAP panels based on current backend mode."""
    backend = _get_gmail_backend() if use_backend else None
    is_imap = _is_imap_selected_in_combo(tab)
    if backend is not None:
        from core.gmail.gmail_backend import GmailBackendMode
        is_imap = backend.mode == GmailBackendMode.IMAP
    oauth_panel = getattr(tab, '_gmail_oauth_panel', None)
    imap_panel = getattr(tab, '_gmail_imap_panel', None)
    _set_visible_if_changed(oauth_panel, not is_imap)
    _set_visible_if_changed(imap_panel, is_imap)


def _on_gmail_authorize_clicked(tab: WidgetsTab) -> None:
    """Start the OAuth flow. Non-blocking — uses internal threaded HTTP server."""
    backend = _get_gmail_backend()
    if backend is None:
        StyledPopup.show_warning(tab, "Gmail", "Gmail backend unavailable.")
        return
    if not getattr(backend, "is_initialized", True):
        _begin_gmail_backend_bootstrap(tab)
        return

    mgr = backend.oauth_manager
    if mgr is None:
        StyledPopup.show_warning(tab, "Gmail", "OAuth subsystem unavailable.")
        return

    _wire_gmail_auth_lifecycle(tab, mgr)

    # Wire signals once per tab instance
    if not getattr(tab, '_gmail_auth_signals_wired', False):
        owner_ref = weakref.ref(tab)

        def _refresh_owner() -> None:
            owner = owner_ref()
            if owner is not None and Shiboken.isValid(owner):
                _refresh_gmail_auth_state(owner)

        def _fail_owner(message: str) -> None:
            owner = owner_ref()
            if owner is not None and Shiboken.isValid(owner):
                _on_gmail_auth_failed(owner, message)

        try:
            backend.auth_state_changed.connect(_refresh_owner)
            mgr.auth_failed.connect(_fail_owner)
        except Exception as exc:
            logger.warning("[GMAIL_TAB] Signal wiring failed: %s", exc)
        tab._gmail_auth_signals_wired = True

    auth_btn = getattr(tab, 'gmail_authorize_btn', None)
    if auth_btn is not None:
        auth_btn.setEnabled(False)
    status_label = getattr(tab, 'gmail_auth_status', None)
    if status_label is not None:
        status_label.setText("Checking OAuth credentials...")
    owner_ref = weakref.ref(tab)

    def _after_refresh(success: bool) -> None:
        owner = owner_ref()
        if owner is None or not Shiboken.isValid(owner):
            return
        if not success:
            if auth_btn is not None:
                auth_btn.setEnabled(True)
            if status_label is not None:
                status_label.setText("OAuth credential check failed")
            return
        _continue_gmail_authorize(owner, backend, mgr)

    try:
        backend.reload_oauth_client_config(
            _get_gmail_bootstrap_thread_manager(tab, backend),
            _after_refresh,
        )
    except Exception as exc:
        logger.warning("[GMAIL_TAB] Failed to refresh OAuth config: %s", exc)
        _after_refresh(False)


def _continue_gmail_authorize(tab: WidgetsTab, backend, mgr) -> None:
    from core.windows.secure_url_launcher import (
        SIGN_IN_NEEDS_USER_DESKTOP, on_secure_desktop, open_folder, open_url)

    if not mgr.client_id:
        app_data = backend.app_data_path
        popup = StyledPopup(
            tab,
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
                StyledPopup.show_info(tab, "Open Folder", message)
        elif result == "retry":
            _on_gmail_authorize_clicked(tab)
        else:
            _refresh_gmail_auth_state(tab)
        return

    auth_btn = getattr(tab, 'gmail_authorize_btn', None)
    status_label = getattr(tab, 'gmail_auth_status', None)
    if on_secure_desktop():
        _refresh_gmail_auth_state(tab)
        if status_label is not None:
            status_label.setText(SIGN_IN_NEEDS_USER_DESKTOP)
        return
    if auth_btn is not None:
        auth_btn.setEnabled(False)
    if status_label is not None:
        status_label.setText("Browser opened — complete sign-in...")

    result = _gmail_connection_controller(tab).start_oauth(backend)
    if not result.success:
        _refresh_gmail_auth_state(tab)


def _wire_gmail_auth_lifecycle(tab: WidgetsTab, manager) -> None:
    """Cancel the local callback listener when its Settings owner is destroyed."""
    if getattr(tab, "_gmail_auth_lifecycle_wired", False):
        return
    try:
        tab.destroyed.connect(
            lambda _obj=None, m=manager: m.cancel_auth_flow()
        )
        tab._gmail_auth_lifecycle_wired = True
    except Exception as exc:
        logger.debug("[GMAIL_TAB] Failed to attach OAuth lifecycle cleanup: %s", exc)


def _on_gmail_auth_failed(tab: WidgetsTab, message: str) -> None:
    """Handle auth failure — re-enable button and show error."""
    logger.warning("[GMAIL_TAB] Auth failed: %s", message)
    auth_btn = getattr(tab, 'gmail_authorize_btn', None)
    if auth_btn is not None:
        auth_btn.setEnabled(True)
    status_label = getattr(tab, 'gmail_auth_status', None)
    if status_label is not None:
        status_label.setText("Sign-in failed")
    StyledPopup.show_warning(tab, "Gmail Sign-In", message or "Authorization failed.")


def _on_gmail_browse_sound(tab: WidgetsTab) -> None:
    """Open a file dialog to pick the notification sound."""
    from PySide6.QtWidgets import QFileDialog
    current = getattr(tab, 'gmail_sound_file', None)
    start_dir = ""
    if current is not None and current.text():
        from pathlib import Path
        p = Path(current.text())
        if p.exists():
            start_dir = str(p.parent)
    path, _ = QFileDialog.getOpenFileName(
        tab, "Choose Notification Sound", start_dir,
        "Audio Files (*.ogg *.wav *.mp3);;All Files (*.*)",
    )
    if path and current is not None:
        current.setText(path)


def _on_gmail_test_sound(tab: WidgetsTab) -> None:
    """Play the currently-configured sound once for testing."""
    try:
        from core.audio.notification_sound import NotificationSoundPlayer
        player = NotificationSoundPlayer.instance()
        path_widget = getattr(tab, 'gmail_sound_file', None)
        vol_widget = getattr(tab, 'gmail_sound_volume', None)
        if path_widget is not None and path_widget.text():
            player.set_file_path(path_widget.text())
        if vol_widget is not None:
            player.set_volume(int(vol_widget.value()))
        player.play()
    except Exception as exc:
        logger.warning("[GMAIL_TAB] Test sound failed: %s", exc)
        StyledPopup.show_warning(tab, "Gmail", f"Test sound failed: {exc}")


def _on_gmail_sign_out_clicked(tab: WidgetsTab) -> None:
    """Revoke and clear credentials for the active backend."""
    backend = _get_gmail_backend()
    if backend is None:
        return
    if not getattr(backend, "is_initialized", True):
        _begin_gmail_backend_bootstrap(tab)
        return
    if not StyledPopup.question(tab, "Sign Out of Gmail", GMAIL_SIGN_OUT_MESSAGE):
        return
    try:
        _gmail_connection_controller(tab).sign_out(backend)
    except Exception as exc:
        logger.warning("[GMAIL_TAB] Sign-out failed: %s", exc)
        StyledPopup.show_warning(tab, "Gmail", "Saved credentials could not be removed. Please retry Sign Out.")
    _refresh_gmail_auth_state(tab)


def _on_gmail_backend_changed(tab: WidgetsTab, mode_text: str) -> None:
    """Handle backend mode combo box change."""
    from core.gmail.gmail_backend import GmailBackendMode
    backend = _get_gmail_backend()
    if backend is None:
        return
    if not getattr(backend, "is_initialized", True):
        _begin_gmail_backend_bootstrap(tab)
        return
    _gmail_connection_controller(tab).select_backend(
        backend,
        GmailBackendMode.IMAP if mode_text == "IMAP (App Password)" else GmailBackendMode.OAUTH,
    )
    _refresh_gmail_auth_state(tab)


def _on_gmail_imap_save(tab: WidgetsTab) -> None:
    """Test IMAP credentials off the UI thread, then save them on success."""
    backend = _get_gmail_backend()
    if backend is None:
        return
    if not getattr(backend, "is_initialized", True):
        _begin_gmail_backend_bootstrap(tab)
        return
    email_field = getattr(tab, 'gmail_imap_email', None)
    pw_field = getattr(tab, 'gmail_imap_password', None)
    if email_field is None or pw_field is None:
        return
    email_addr = email_field.text().strip()
    app_pw = pw_field.text().strip()
    if not email_addr or not app_pw:
        StyledPopup.show_warning(tab, "Gmail IMAP", "Email and App Password are both required.")
        return

    status_label = getattr(tab, 'gmail_auth_status', None)
    if status_label:
        status_label.setText("Testing connection...")
    save_btn = getattr(tab, 'gmail_imap_save_btn', None)
    if save_btn is not None:
        save_btn.setEnabled(False)

    generation = int(getattr(tab, "_gmail_imap_save_generation", 0)) + 1
    tab._gmail_imap_save_generation = generation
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
    tab.destroyed.connect(cancel_request)

    def _test_credentials():
        return GmailConnectionController().verify_and_prepare_imap(backend, request, email_addr, app_pw)

    def _finish(result) -> None:
        def _apply_result() -> None:
            from core.gmail.imap_credentials import PreparedImapSave
            # Publication needs no widget: once the worker committed the file the
            # credential is the user's saved one, even if this tab is gone.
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
            tab_alive = Shiboken.isValid(tab)
            if tab_alive:
                try:
                    tab.destroyed.disconnect(cancel_request)
                except (RuntimeError, TypeError):
                    pass
            # A newer Save press owns the button and status; an old one stays silent.
            if not tab_alive or getattr(tab, "_gmail_imap_save_generation", None) != generation:
                return
            # Every exit of this request re-enables Save and says what happened.
            if save_btn is not None:
                save_btn.setEnabled(True)
            if published:
                if status_label:
                    status_label.setText(operation.message)
                StyledPopup.show_success(tab, "Gmail IMAP", "Connection successful!")
            elif isinstance(prepared, PreparedImapSave):
                if status_label:
                    status_label.setText("Save was cancelled; the saved Gmail connection is unchanged.")
            elif not getattr(result, "success", False):
                if was_cancelled:
                    if status_label:
                        status_label.setText("Save was cancelled; the saved Gmail connection is unchanged.")
                    return
                if status_label:
                    status_label.setText("Gmail verification or encrypted storage failed; saved connection was left unchanged.")
                StyledPopup.show_warning(tab, "Gmail IMAP", "Could not verify and store the connection securely. Please try again.")
            elif isinstance(operation, GmailOperationResult) and operation.storage_unavailable:
                if status_label:
                    status_label.setText(operation.message)
                StyledPopup.show_warning(tab, "Gmail IMAP", operation.message)
            elif not (isinstance(operation, GmailOperationResult) and operation.success):
                if status_label:
                    status_label.setText("IMAP login failed")
                StyledPopup.show_warning(
                    tab, "Gmail IMAP",
                    "Login failed. Check your email and app password.\n\n"
                    "Make sure:\n"
                    "  - 2-Step Verification is enabled on your Google account\n"
                    "  - You generated an App Password at myaccount.google.com/apppasswords\n"
                    "  - You entered the 16-character app password (not your regular password)"
                )
            if published:
                _refresh_gmail_auth_state(tab)

        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        manager = _get_gmail_thread_manager(tab)
        manager.submit_io_task(
            _test_credentials,
            task_id=f"gmail_imap_save_test_{generation}",
            callback=_finish,
        )
    except Exception as exc:
        backend.finish_imap_save(request)
        try:
            tab.destroyed.disconnect(cancel_request)
        except (RuntimeError, TypeError):
            pass
        logger.warning("[GMAIL_TAB] Failed to submit IMAP test task: %s", exc)
        if save_btn is not None:
            save_btn.setEnabled(True)
        if status_label:
            status_label.setText("IMAP test could not start")
        StyledPopup.show_warning(tab, "Gmail IMAP", "Could not start IMAP connection test.")


def build_gmail_ui(tab: WidgetsTab, layout: QVBoxLayout) -> QWidget:
    """Build Gmail section UI and attach widgets to tab instance.

    GUARDRAIL: Only these controls may live outside a bucket:
      - Enable checkbox
    ALL other settings MUST be placed inside a collapsed-by-default bucket.
    Bucket persistence is sparse and one-open-per-page; no Gmail bucket is
    privileged open on a fresh profile. When adding new interactable settings,
    create or extend a bucket.

    Returns the Gmail container widget.
    """
    from ui.tabs.widgets_tab import NoWheelSlider

    gmail_group = QGroupBox("Gmail Widget")
    style_group_box(gmail_group)
    gmail_layout = QVBoxLayout(gmail_group)
    gmail_layout.setSpacing(16)

    # Enable checkbox
    tab.gmail_enabled = QCheckBox("Enable Gmail Widget")
    tab.gmail_enabled.setProperty("circleIndicator", True)
    tab.gmail_enabled.setChecked(tab._default_bool('gmail', 'enabled'))
    tab.gmail_enabled.stateChanged.connect(tab._save_settings)
    tab.gmail_enabled.stateChanged.connect(tab._update_stack_status)
    gmail_layout.addWidget(tab.gmail_enabled)

    # Controls container
    tab._gmail_controls_container = QWidget()
    _gc = QVBoxLayout(tab._gmail_controls_container)
    _gc.setContentsMargins(0, 0, 0, 12)
    _gc.setSpacing(12)

    backend_toggle, backend_body, backend_inner = build_bucket_toggle(
        _gc, "Backend",
        expanded=tab.get_gmail_bucket_state("backend"),
        on_toggle=lambda checked: tab.set_gmail_bucket_state("backend", checked),
        defer_initial_visibility=True,
    )
    tab._gmail_backend_body = backend_body
    backend_body.setEnabled(False)

    gmail_info = QLabel(
        "Shows recent Gmail messages. Choose a backend below to connect."
    )
    gmail_info.setWordWrap(True)
    shared_styles.apply_shared_label_style(gmail_info, "INFO_LABEL_STYLE")
    backend_inner.addWidget(gmail_info)

    # ------------------------------------------------------------------
    # Backend mode selector
    # ------------------------------------------------------------------
    mode_row = _aligned_row(backend_inner, "Backend:")
    tab.gmail_backend_combo = StyledComboBox()
    tab.gmail_backend_combo.addItems(["IMAP (App Password)", "OAuth (Advanced)"])
    tab.gmail_backend_combo.currentTextChanged.connect(
        lambda text: _on_gmail_backend_changed(tab, text)
    )
    mode_row.addWidget(tab.gmail_backend_combo)
    mode_row.addStretch()

    # ------------------------------------------------------------------
    # IMAP panel: email + app password + save/test
    # ------------------------------------------------------------------
    tab._gmail_imap_panel = QWidget()
    imap_layout = QVBoxLayout(tab._gmail_imap_panel)
    imap_layout.setContentsMargins(0, 0, 0, 0)
    imap_layout.setSpacing(8)

    imap_info = QLabel(
        "Enter your Gmail address and an <b>App Password</b>.<br>"
        "Create one at <a href='https://myaccount.google.com/apppasswords'>"
        "myaccount.google.com/apppasswords</a> (requires 2-Step Verification)."
    )
    imap_info.setWordWrap(True)
    imap_info.setOpenExternalLinks(True)
    shared_styles.apply_shared_label_style(imap_info, "INFO_LABEL_STYLE")
    imap_layout.addWidget(imap_info)

    email_row = _aligned_row(imap_layout, "Email:")
    tab.gmail_imap_email = QLineEdit()
    tab.gmail_imap_email.setPlaceholderText("you@gmail.com")
    tab.gmail_imap_email.setMinimumWidth(260)
    email_row.addWidget(tab.gmail_imap_email)
    email_row.addStretch()

    pw_row = _aligned_row(imap_layout, "App Password:")
    tab.gmail_imap_password = QLineEdit()
    tab.gmail_imap_password.setPlaceholderText("xxxx xxxx xxxx xxxx")
    tab.gmail_imap_password.setEchoMode(QLineEdit.EchoMode.Password)
    tab.gmail_imap_password.setMinimumWidth(260)
    pw_row.addWidget(tab.gmail_imap_password)

    tab.gmail_imap_save_btn = OutlinedButton("Save && Test", role="standard")
    tab.gmail_imap_save_btn.setToolTip(GMAIL_SAVE_TEST_TIP)
    tab.gmail_imap_save_btn.clicked.connect(lambda: _on_gmail_imap_save(tab))
    pw_row.addWidget(tab.gmail_imap_save_btn)
    pw_row.addStretch()

    backend_inner.addWidget(tab._gmail_imap_panel)

    # ------------------------------------------------------------------
    # OAuth panel (shown when OAuth mode selected)
    # ------------------------------------------------------------------
    tab._gmail_oauth_panel = QWidget()
    oauth_layout = QVBoxLayout(tab._gmail_oauth_panel)
    oauth_layout.setContentsMargins(0, 0, 0, 0)
    oauth_layout.setSpacing(8)

    oauth_info = QLabel(
        "OAuth requires a Google Cloud project with gmail.metadata scope. "
        "This is a <b>restricted</b> scope — in Testing mode, tokens expire every 7 days."
    )
    oauth_info.setWordWrap(True)
    shared_styles.apply_shared_label_style(oauth_info, "INFO_LABEL_STYLE")
    oauth_layout.addWidget(oauth_info)

    backend_inner.addWidget(tab._gmail_oauth_panel)

    # ------------------------------------------------------------------
    # Account status / Authorize / Sign Out (shared between modes)
    # ------------------------------------------------------------------
    auth_row = _aligned_row(backend_inner, "Account:")
    tab.gmail_auth_status = QLabel("")
    tab.gmail_auth_status.setStyleSheet(STATUS_LABEL_STYLE)
    tab.gmail_auth_status.setMinimumWidth(180)
    auth_row.addWidget(tab.gmail_auth_status)

    tab.gmail_authorize_btn = OutlinedButton("Authorize", role="standard")
    tab.gmail_sign_out_btn = OutlinedButton("Sign Out", role="standard")
    tab.gmail_authorize_btn.setToolTip(GMAIL_AUTHORIZE_TIP)
    tab.gmail_sign_out_btn.setToolTip(GMAIL_SIGN_OUT_TIP)
    auth_row.addWidget(tab.gmail_authorize_btn)
    auth_row.addWidget(tab.gmail_sign_out_btn)
    auth_row.addStretch()

    tab.gmail_authorize_btn.clicked.connect(lambda: _on_gmail_authorize_clicked(tab))
    tab.gmail_sign_out_btn.clicked.connect(lambda: _on_gmail_sign_out_clicked(tab))

    tab.gmail_auth_status.setText("Gmail status loading...")
    _update_backend_panels(tab, use_backend=False)
    _set_visible_if_changed(tab.gmail_authorize_btn, False)
    _set_visible_if_changed(tab.gmail_sign_out_btn, False)
    _queue_gmail_auth_refresh(tab)

    # Layout bucket
    layout_toggle, layout_body, layout_inner = build_bucket_toggle(
        _gc, "Layout",
        expanded=tab.get_gmail_bucket_state("layout"),
        on_toggle=lambda checked: tab.set_gmail_bucket_state("layout", checked),
        defer_initial_visibility=True,
    )

    # Monitor
    disp_row = _aligned_row(layout_inner, "Display:")
    tab.gmail_monitor_combo = StyledComboBox(size_variant="compact")
    tab.gmail_monitor_combo.addItems(["ALL", "1", "2", "3"])
    tab.gmail_monitor_combo.currentTextChanged.connect(tab._save_settings)
    tab.gmail_monitor_combo.currentTextChanged.connect(tab._update_stack_status)
    disp_row.addWidget(tab.gmail_monitor_combo)
    gmail_monitor_default = _gmail_default(tab, 'monitor')
    tab._set_combo_text(tab.gmail_monitor_combo, str(gmail_monitor_default))
    disp_row.addStretch()

    # Position
    pos_row = _aligned_row(layout_inner, "Position:")
    tab.gmail_position = StyledComboBox()
    tab.gmail_position.addItems(list(get_widget_position_option_labels("gmail")))
    tab.gmail_position.currentTextChanged.connect(tab._save_settings)
    tab.gmail_position.currentTextChanged.connect(tab._update_stack_status)
    pos_row.addWidget(tab.gmail_position)
    tab._set_combo_text(tab.gmail_position, tab._default_str('gmail', 'position'))
    tab.gmail_stack_status = QLabel("")
    tab.gmail_stack_status.setMinimumWidth(100)
    tab.gmail_stack_status.setStyleSheet(STATUS_LABEL_STYLE)
    pos_row.addWidget(tab.gmail_stack_status)
    pos_row.addStretch()

    # Width
    width_row = _aligned_row(layout_inner, "Width:")
    tab.gmail_width = QSpinBox()
    tab.gmail_width.setRange(200, 1200)
    tab.gmail_width.setSingleStep(10)
    tab.gmail_width.setValue(tab._default_int('gmail', 'width'))
    tab.gmail_width.setAccelerated(True)
    tab.gmail_width.setSuffix(" px")
    tab.gmail_width.valueChanged.connect(tab._save_settings)
    width_row.addWidget(tab.gmail_width)
    width_row.addStretch()

    # Limit
    limit_row = _aligned_row(layout_inner, "Max Emails:")
    tab.gmail_limit = QSpinBox()
    tab.gmail_limit.setRange(LIST_WIDGET_MIN_CAPACITY, LIST_WIDGET_MAX_CAPACITY)
    tab.gmail_limit.setValue(
        clamp_list_capacity(
            tab._default_int('gmail', 'limit'),
            default=int(_gmail_default(tab, 'limit')),
        )
    )
    tab.gmail_limit.setAccelerated(True)
    tab.gmail_limit.valueChanged.connect(tab._save_settings)
    limit_row.addWidget(tab.gmail_limit)
    limit_row.addStretch()

    # Refresh interval
    refresh_row = _aligned_row(layout_inner, "Refresh:")
    tab.gmail_refresh = QSpinBox()
    tab.gmail_refresh.setRange(1, 60)
    tab.gmail_refresh.setValue(tab._default_int('gmail', 'refresh_minutes'))
    tab.gmail_refresh.setAccelerated(True)
    tab.gmail_refresh.setSuffix(" min")
    tab.gmail_refresh.valueChanged.connect(tab._save_settings)
    refresh_row.addWidget(tab.gmail_refresh)
    refresh_row.addStretch()

    # Filter label
    filter_row = _aligned_row(layout_inner, "Label Filter:")
    tab.gmail_filter_label = QLineEdit()
    tab.gmail_filter_label.setText(tab._default_str('gmail', 'filter_label'))
    tab.gmail_filter_label.setPlaceholderText("e.g. INBOX, CATEGORY_PRIMARY")
    tab.gmail_filter_label.setMinimumWidth(180)
    tab.gmail_filter_label.textChanged.connect(tab._save_settings)
    filter_row.addWidget(tab.gmail_filter_label)
    filter_row.addStretch()

    account_slot_row = _aligned_row(layout_inner, "Account Slot:")
    tab.gmail_account_slot = QSpinBox()
    tab.gmail_account_slot.setRange(0, 9)
    tab.gmail_account_slot.setValue(tab._default_int('gmail', 'account_slot'))
    tab.gmail_account_slot.setAccelerated(True)
    tab.gmail_account_slot.valueChanged.connect(tab._save_settings)
    account_slot_row.addWidget(tab.gmail_account_slot)
    account_slot_row.addStretch()

    # Appearance bucket
    appearance_toggle, appearance_body, appearance_inner = build_bucket_toggle(
        _gc, "Appearance",
        expanded=tab.get_gmail_bucket_state("appearance"),
        on_toggle=lambda checked: tab.set_gmail_bucket_state("appearance", checked),
        defer_initial_visibility=True,
    )

    # Font family
    from ui.widgets import StyledFontComboBox
    font_row = _aligned_row(appearance_inner, "Font:")
    tab.gmail_font_combo = StyledFontComboBox(size_variant="hero")
    default_font = tab._default_str('gmail', 'font_family')
    tab.gmail_font_combo.setCurrentFont(QFont(default_font))
    tab.gmail_font_combo.currentFontChanged.connect(tab._save_settings)
    font_row.addWidget(tab.gmail_font_combo)
    font_row.addStretch()

    # Font size
    fsize_row = _aligned_row(appearance_inner, "Font Size:")
    tab.gmail_font_size = QSpinBox()
    tab.gmail_font_size.setRange(8, 48)
    tab.gmail_font_size.setValue(tab._default_int('gmail', 'font_size'))
    tab.gmail_font_size.setAccelerated(True)
    tab.gmail_font_size.valueChanged.connect(tab._save_settings)
    fsize_row.addWidget(tab.gmail_font_size)
    fsize_row.addWidget(create_inline_label("px"))
    fsize_row.addStretch()

    # Margin
    margin_row = _aligned_row(appearance_inner, "Margin:")
    tab.gmail_margin = QSpinBox()
    tab.gmail_margin.setRange(0, 100)
    tab.gmail_margin.setValue(tab._default_int('gmail', 'margin'))
    tab.gmail_margin.setAccelerated(True)
    tab.gmail_margin.valueChanged.connect(tab._save_settings)
    margin_row.addWidget(tab.gmail_margin)
    margin_row.addWidget(create_inline_label("px"))
    margin_row.addStretch()

    # Boolean toggles
    appearance_inner.addSpacing(8)

    tab.gmail_show_sender = QCheckBox("Show Sender Name")
    tab.gmail_show_sender.setProperty("circleIndicator", True)
    tab.gmail_show_sender.setChecked(tab._default_bool('gmail', 'show_sender'))
    tab.gmail_show_sender.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_sender)

    tab.gmail_show_subject = QCheckBox("Show Subject Line")
    tab.gmail_show_subject.setProperty("circleIndicator", True)
    tab.gmail_show_subject.setChecked(tab._default_bool('gmail', 'show_subject'))
    tab.gmail_show_subject.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_subject)

    tab.gmail_show_envelope = QCheckBox("Show Envelope Icon")
    tab.gmail_show_envelope.setProperty("circleIndicator", True)
    tab.gmail_show_envelope.setChecked(tab._default_bool('gmail', 'show_envelope_icon'))
    tab.gmail_show_envelope.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_envelope)

    tab.gmail_show_three_dot = QCheckBox("Show Action Menu (Three-Dot)")
    tab.gmail_show_three_dot.setProperty("circleIndicator", True)
    tab.gmail_show_three_dot.setChecked(tab._default_bool('gmail', 'show_three_dot_menu'))
    tab.gmail_show_three_dot.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_three_dot)

    tab.gmail_show_refresh_spiral = QCheckBox("Show Refresh Spiral")
    tab.gmail_show_refresh_spiral.setProperty("circleIndicator", True)
    tab.gmail_show_refresh_spiral.setChecked(tab._default_bool('gmail', 'show_refresh_spiral'))
    tab.gmail_show_refresh_spiral.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_refresh_spiral)

    tab.gmail_show_unread_count = QCheckBox("Show Unread Count in Header")
    tab.gmail_show_unread_count.setProperty("circleIndicator", True)
    tab.gmail_show_unread_count.setChecked(tab._default_bool('gmail', 'show_unread_count_in_header'))
    tab.gmail_show_unread_count.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_unread_count)

    tab.gmail_show_header_border = QCheckBox("Show Header Border")
    tab.gmail_show_header_border.setProperty("circleIndicator", True)
    tab.gmail_show_header_border.setChecked(tab._default_bool('gmail', 'show_header_border'))
    tab.gmail_show_header_border.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_header_border)

    tab.gmail_show_timestamp = QCheckBox("Show Time Received")
    tab.gmail_show_timestamp.setProperty("circleIndicator", True)
    tab.gmail_show_timestamp.setChecked(tab._default_bool('gmail', 'show_timestamp'))
    tab.gmail_show_timestamp.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_timestamp)

    date_mode_row = _aligned_row(appearance_inner, "Date Style:")
    tab.gmail_date_display_mode = StyledComboBox(size_variant="compact")
    tab.gmail_date_display_mode.addItems(["Relative", "Numerical", "Words"])
    tab.gmail_date_display_mode.currentTextChanged.connect(tab._save_settings)
    tab.gmail_date_display_mode.setEnabled(tab.gmail_show_timestamp.isChecked())
    tab.gmail_show_timestamp.stateChanged.connect(
        lambda state: tab.gmail_date_display_mode.setEnabled(bool(state))
    )
    tab._set_combo_text(
        tab.gmail_date_display_mode,
        _gmail_date_mode_text(tab, tab._default_str('gmail', 'date_display_mode')),
    )
    date_mode_row.addWidget(tab.gmail_date_display_mode)
    date_mode_row.addStretch()

    tab.gmail_group_threads = QCheckBox("Group Similar Email Threads")
    tab.gmail_group_threads.setProperty("circleIndicator", True)
    tab.gmail_group_threads.setChecked(tab._default_bool('gmail', 'group_threads'))
    tab.gmail_group_threads.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_group_threads)

    tab.gmail_auto_title_case = QCheckBox("Auto Title-Case Subjects")
    tab.gmail_auto_title_case.setProperty("circleIndicator", True)
    tab.gmail_auto_title_case.setChecked(tab._default_bool('gmail', 'auto_title_case'))
    tab.gmail_auto_title_case.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_auto_title_case)

    tab.gmail_clean_sender_names = QCheckBox("Clean Up Sender Names")
    tab.gmail_clean_sender_names.setProperty("circleIndicator", True)
    tab.gmail_clean_sender_names.setChecked(tab._default_bool('gmail', 'clean_sender_names'))
    tab.gmail_clean_sender_names.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_clean_sender_names)

    text_limit_row = _aligned_row(appearance_inner, "Text Limits:")
    text_limit_grid = QGridLayout()
    text_limit_grid.setContentsMargins(0, 0, 0, 0)
    text_limit_grid.setHorizontalSpacing(20)
    text_limit_grid.setVerticalSpacing(0)
    text_limit_grid.setColumnMinimumWidth(0, 112)
    text_limit_grid.setColumnMinimumWidth(2, 136)
    tab.gmail_max_sender_words = QSpinBox()
    tab.gmail_max_sender_words.setRange(0, 20)
    tab.gmail_max_sender_words.setSpecialValueText("Off")
    tab.gmail_max_sender_words.setValue(tab._default_int('gmail', 'max_sender_words'))
    tab.gmail_max_sender_words.setAccelerated(True)
    tab.gmail_max_sender_words.valueChanged.connect(tab._save_settings)
    text_limit_grid.addWidget(create_inline_label("Sender Words"), 0, 0)
    text_limit_grid.addWidget(tab.gmail_max_sender_words, 0, 1)

    tab.gmail_max_subject_words = QSpinBox()
    tab.gmail_max_subject_words.setRange(0, 30)
    tab.gmail_max_subject_words.setSpecialValueText("Off")
    tab.gmail_max_subject_words.setValue(tab._default_int('gmail', 'max_subject_words'))
    tab.gmail_max_subject_words.setAccelerated(True)
    tab.gmail_max_subject_words.valueChanged.connect(tab._save_settings)
    text_limit_grid.addWidget(create_inline_label("Subject Words"), 0, 2)
    text_limit_grid.addWidget(tab.gmail_max_subject_words, 0, 3)
    text_limit_grid.setColumnStretch(4, 1)
    text_limit_row.addLayout(text_limit_grid)
    text_limit_row.addStretch()

    balance_row = _aligned_row(appearance_inner, "Text Balance:")
    tab.gmail_sender_subject_ratio = NoWheelSlider(Qt.Orientation.Horizontal)
    tab.gmail_sender_subject_ratio.setRange(10, 80)
    tab.gmail_sender_subject_ratio.setInvertedAppearance(True)
    tab.gmail_sender_subject_ratio.setInvertedControls(True)
    tab.gmail_sender_subject_ratio.setMinimumWidth(220)
    tab.gmail_sender_subject_ratio.setValue(
        tab._default_int('gmail', 'sender_subject_ratio')
    )
    tab.gmail_sender_subject_ratio.setToolTip(
        "Move left for more sender space or right for more subject space. "
        "The split is applied only after timestamp, icon, menu, and spacing reserves."
    )
    tab.gmail_sender_subject_ratio.valueChanged.connect(
        lambda _value: _update_gmail_text_balance_label(tab)
    )
    tab.gmail_sender_subject_ratio.valueChanged.connect(tab._save_settings)
    tab.gmail_sender_subject_ratio_label = QLabel()
    tab.gmail_sender_subject_ratio_label.setMinimumWidth(166)
    _update_gmail_text_balance_label(tab)
    balance_row.addWidget(tab.gmail_sender_subject_ratio)
    balance_row.addWidget(tab.gmail_sender_subject_ratio_label)
    balance_row.addStretch()

    tab.gmail_desaturate = QCheckBox("Desaturate Logo When No Unread")
    tab.gmail_desaturate.setProperty("circleIndicator", True)
    tab.gmail_desaturate.setChecked(tab._default_bool('gmail', 'desaturate_when_no_unread'))
    tab.gmail_desaturate.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_desaturate)

    appearance_inner.addSpacing(8)

    # Background frame
    tab.gmail_show_background = QCheckBox("Show Background Frame")
    tab.gmail_show_background.setProperty("circleIndicator", True)
    tab.gmail_show_background.setChecked(tab._default_bool('gmail', 'show_background'))
    tab.gmail_show_background.stateChanged.connect(tab._save_settings)
    appearance_inner.addWidget(tab.gmail_show_background)
    add_surface_material_row(tab, _aligned_row(appearance_inner, "Surface Material:"), "gmail")

    appearance_inner.addSpacing(8)

    # Background opacity
    opacity_row = _aligned_row(appearance_inner, "Background Opacity:")
    tab.gmail_bg_opacity = NoWheelSlider(Qt.Orientation.Horizontal)
    tab.gmail_bg_opacity.setMinimum(0)
    tab.gmail_bg_opacity.setMaximum(100)
    gmail_bg_opacity_pct = int(round(tab._default_float('gmail', 'bg_opacity') * 100))
    tab.gmail_bg_opacity.setValue(gmail_bg_opacity_pct)
    tab.gmail_bg_opacity.setTickPosition(QSlider.TickPosition.TicksBelow)
    tab.gmail_bg_opacity.setTickInterval(10)
    tab.gmail_bg_opacity.valueChanged.connect(tab._save_settings)
    opacity_row.addWidget(tab.gmail_bg_opacity)
    tab.gmail_bg_opacity_label = QLabel(f"{gmail_bg_opacity_pct}%")
    tab.gmail_bg_opacity.valueChanged.connect(
        lambda v: tab.gmail_bg_opacity_label.setText(f"{v}%")
    )
    tab.gmail_bg_opacity_label.setMinimumWidth(50)
    opacity_row.addWidget(tab.gmail_bg_opacity_label)

    # Text color
    color_row = _swatch_row(appearance_inner, "Text Colour:")
    tab.gmail_color_btn = ColorSwatchButton(title="Choose Gmail Text Colour")
    tab.gmail_color_btn.set_color(tab._gmail_color)
    tab.gmail_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_gmail_color', c), tab._save_settings())
    )
    color_row.addWidget(tab.gmail_color_btn)
    color_row.addStretch()

    # Header Fill/Text/Border are shared Widget Theme semantics. The old
    # family swatches are intentionally absent; legacy persisted colours can be
    # normalized explicitly from General -> Style Overrides.

    # Background color
    bg_color_row = _swatch_row(appearance_inner, "Background Colour:")
    tab.gmail_bg_color_btn = ColorSwatchButton(title="Choose Gmail Background Colour")
    tab.gmail_bg_color_btn.set_color(tab._gmail_bg_color)
    tab.gmail_bg_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_gmail_bg_color', c), tab._save_settings())
    )
    bg_color_row.addWidget(tab.gmail_bg_color_btn)
    bg_color_row.addStretch()

    # Border color
    border_color_row = _swatch_row(appearance_inner, "Border Colour:")
    tab.gmail_border_color_btn = ColorSwatchButton(title="Choose Gmail Border Colour")
    tab.gmail_border_color_btn.set_color(tab._gmail_border_color)
    tab.gmail_border_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_gmail_border_color', c), tab._save_settings())
    )
    border_color_row.addWidget(tab.gmail_border_color_btn)
    border_color_row.addStretch()

    # Border opacity
    border_opacity_row = _aligned_row(appearance_inner, "Border Opacity:")
    tab.gmail_border_opacity = NoWheelSlider(Qt.Orientation.Horizontal)
    tab.gmail_border_opacity.setMinimum(0)
    tab.gmail_border_opacity.setMaximum(100)
    gmail_border_opacity_pct = int(round(tab._default_float('gmail', 'border_opacity') * 100))
    tab.gmail_border_opacity.setValue(gmail_border_opacity_pct)
    tab.gmail_border_opacity.setTickPosition(QSlider.TickPosition.TicksBelow)
    tab.gmail_border_opacity.setTickInterval(10)
    tab.gmail_border_opacity.valueChanged.connect(tab._save_settings)
    border_opacity_row.addWidget(tab.gmail_border_opacity)
    tab.gmail_border_opacity_label = QLabel(f"{gmail_border_opacity_pct}%")
    tab.gmail_border_opacity.valueChanged.connect(
        lambda v: tab.gmail_border_opacity_label.setText(f"{v}%")
    )
    tab.gmail_border_opacity_label.setMinimumWidth(50)
    border_opacity_row.addWidget(tab.gmail_border_opacity_label)

    # Separators bucket
    sep_toggle, sep_body, sep_inner = build_bucket_toggle(
        _gc, "Separators",
        expanded=tab.get_gmail_bucket_state("separators"),
        on_toggle=lambda checked: tab.set_gmail_bucket_state("separators", checked),
        defer_initial_visibility=True,
    )

    tab.gmail_show_separators = QCheckBox("Show Separator Lines")
    tab.gmail_show_separators.setProperty("circleIndicator", True)
    tab.gmail_show_separators.setChecked(tab._default_bool('gmail', 'show_separators'))
    tab.gmail_show_separators.stateChanged.connect(tab._save_settings)
    sep_inner.addWidget(tab.gmail_show_separators)

    sep_color_row = _swatch_row(sep_inner, "Separator Colour:")
    tab.gmail_separator_color_btn = ColorSwatchButton(title="Choose Separator Colour")
    tab.gmail_separator_color_btn.set_color(tab._gmail_separator_color)
    tab.gmail_separator_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_gmail_separator_color', c), tab._save_settings())
    )
    sep_color_row.addWidget(tab.gmail_separator_color_btn)
    sep_color_row.addStretch()

    sep_thick_row = _aligned_row(sep_inner, "Separator Thickness:")
    tab.gmail_separator_thickness = QSpinBox()
    tab.gmail_separator_thickness.setRange(1, 4)
    tab.gmail_separator_thickness.setValue(tab._default_int('gmail', 'separator_thickness'))
    tab.gmail_separator_thickness.setAccelerated(True)
    tab.gmail_separator_thickness.valueChanged.connect(tab._save_settings)
    sep_thick_row.addWidget(tab.gmail_separator_thickness)
    sep_thick_row.addWidget(create_inline_label("px"))
    sep_thick_row.addStretch()

    bsep_color_row = _swatch_row(sep_inner, "Boundary Colour:")
    tab.gmail_boundary_separator_color_btn = ColorSwatchButton(title="Choose Boundary Separator Colour")
    tab.gmail_boundary_separator_color_btn.set_color(tab._gmail_boundary_separator_color)
    tab.gmail_boundary_separator_color_btn.color_changed.connect(
        lambda c: (setattr(tab, '_gmail_boundary_separator_color', c), tab._save_settings())
    )
    bsep_color_row.addWidget(tab.gmail_boundary_separator_color_btn)
    bsep_color_row.addStretch()

    bsep_thick_row = _aligned_row(sep_inner, "Boundary Thickness:")
    tab.gmail_boundary_separator_thickness = QSpinBox()
    tab.gmail_boundary_separator_thickness.setRange(1, 6)
    tab.gmail_boundary_separator_thickness.setValue(tab._default_int('gmail', 'boundary_separator_thickness'))
    tab.gmail_boundary_separator_thickness.setAccelerated(True)
    tab.gmail_boundary_separator_thickness.valueChanged.connect(tab._save_settings)
    bsep_thick_row.addWidget(tab.gmail_boundary_separator_thickness)
    bsep_thick_row.addWidget(create_inline_label("px"))
    bsep_thick_row.addStretch()

    # Sound bucket
    sound_toggle, sound_body, sound_inner = build_bucket_toggle(
        _gc, "Notification Sound",
        expanded=tab.get_gmail_bucket_state("sound"),
        on_toggle=lambda checked: tab.set_gmail_bucket_state("sound", checked),
        defer_initial_visibility=True,
    )

    tab.gmail_play_sound = QCheckBox("Play Sound on New Mail")
    tab.gmail_play_sound.setProperty("circleIndicator", True)
    tab.gmail_play_sound.setChecked(tab._default_bool('gmail', 'play_sound_on_new_mail'))
    tab.gmail_play_sound.stateChanged.connect(tab._save_settings)
    sound_inner.addWidget(tab.gmail_play_sound)

    # Sound file path
    sound_path_row = _aligned_row(sound_inner, "Sound File:")
    tab.gmail_sound_file = QLineEdit()
    tab.gmail_sound_file.setText(tab._default_str('gmail', 'sound_file_path'))
    tab.gmail_sound_file.setPlaceholderText("Path to .ogg/.wav/.mp3")
    tab.gmail_sound_file.setMinimumWidth(220)
    tab.gmail_sound_file.textChanged.connect(tab._save_settings)
    sound_path_row.addWidget(tab.gmail_sound_file)

    tab.gmail_sound_browse_btn = OutlinedButton("Browse...", role="standard")
    tab.gmail_sound_browse_btn.clicked.connect(lambda: _on_gmail_browse_sound(tab))
    sound_path_row.addWidget(tab.gmail_sound_browse_btn)

    tab.gmail_sound_test_btn = OutlinedButton("Test", role="standard")
    tab.gmail_sound_test_btn.clicked.connect(lambda: _on_gmail_test_sound(tab))
    sound_path_row.addWidget(tab.gmail_sound_test_btn)
    sound_path_row.addStretch()

    # Sound volume
    sound_vol_row = _aligned_row(sound_inner, "Sound Volume:")
    tab.gmail_sound_volume = NoWheelSlider(Qt.Orientation.Horizontal)
    tab.gmail_sound_volume.setMinimum(0)
    tab.gmail_sound_volume.setMaximum(100)
    tab.gmail_sound_volume.setValue(tab._default_int('gmail', 'sound_volume_percent'))
    tab.gmail_sound_volume.setTickPosition(QSlider.TickPosition.TicksBelow)
    tab.gmail_sound_volume.setTickInterval(10)
    tab.gmail_sound_volume.valueChanged.connect(tab._save_settings)
    sound_vol_row.addWidget(tab.gmail_sound_volume)
    tab.gmail_sound_volume_label = QLabel(f"{tab.gmail_sound_volume.value()}%")
    tab.gmail_sound_volume.valueChanged.connect(
        lambda v: tab.gmail_sound_volume_label.setText(f"{v}%")
    )
    tab.gmail_sound_volume_label.setMinimumWidth(50)
    sound_vol_row.addWidget(tab.gmail_sound_volume_label)

    for toggle, body in (
        (backend_toggle, backend_body),
        (layout_toggle, layout_body),
        (appearance_toggle, appearance_body),
        (sep_toggle, sep_body),
        (sound_toggle, sound_body),
    ):
        _finalize_bucket_body(toggle, body)

    gmail_layout.addWidget(tab._gmail_controls_container)
    tab.gmail_enabled.stateChanged.connect(lambda: _update_gmail_enabled_visibility(tab))
    _update_gmail_enabled_visibility(tab)

    container = QWidget()
    container_layout = QVBoxLayout(container)
    container_layout.setContentsMargins(0, 20, 0, 0)
    container_layout.addWidget(gmail_group)
    return container


def load_gmail_settings(tab: WidgetsTab, widgets: dict) -> None:
    """Load gmail settings from widgets config dict."""
    def _apply_color(btn_attr: str, color_attr: str) -> None:
        btn = getattr(tab, btn_attr, None)
        color = getattr(tab, color_attr, None)
        if btn is not None and color is not None and hasattr(btn, "set_color"):
            try:
                btn.set_color(color)
            except Exception:
                logger.debug("[GMAIL_TAB] Failed to sync %s", btn_attr, exc_info=True)

    gmail_config = widgets.get('gmail', {})
    if not isinstance(gmail_config, dict):
        gmail_config = {}
    gmail_defaults = {
        key: _gmail_default(tab, key)
        for key in (
            'enabled', 'position', 'monitor', 'limit', 'refresh_minutes',
            'filter_label', 'account_slot', 'width', 'font_family',
            'font_size', 'margin', 'show_sender', 'show_subject',
            'show_envelope_icon', 'show_three_dot_menu', 'show_refresh_spiral',
            'show_unread_count_in_header', 'show_header_border',
            'show_separators', 'show_timestamp', 'date_display_mode',
            'group_threads', 'auto_title_case', 'clean_sender_names',
            'max_sender_words', 'sender_subject_ratio', 'max_subject_words',
            'desaturate_when_no_unread',
            'show_background', 'bg_opacity',
            'border_opacity', 'separator_thickness',
            'boundary_separator_thickness', 'play_sound_on_new_mail',
            'sound_file_path', 'sound_volume_percent', 'color',
            'bg_color', 'border_color', 'header_fill_color', 'header_text_color', 'header_border_color', 'separator_color',
            'boundary_separator_color',
        )
    }

    with _block_gmail_setting_signals(tab):
        tab.gmail_enabled.setChecked(tab._config_bool('gmail', gmail_config, 'enabled'))

        gmail_pos = tab._config_str('gmail', gmail_config, 'position')
        idx = tab.gmail_position.findText(gmail_pos)
        if idx >= 0:
            tab.gmail_position.setCurrentIndex(idx)

        mon_sel = gmail_config.get('monitor', gmail_defaults['monitor'])
        mon_text = str(mon_sel) if isinstance(mon_sel, (int, str)) else str(gmail_defaults['monitor'])
        mon_idx = tab.gmail_monitor_combo.findText(mon_text)
        if mon_idx >= 0:
            tab.gmail_monitor_combo.setCurrentIndex(mon_idx)

        tab.gmail_limit.setValue(
            clamp_list_capacity(
                tab._config_int('gmail', gmail_config, 'limit'),
                default=int(gmail_defaults['limit']),
            )
        )
        tab.gmail_refresh.setValue(tab._config_int('gmail', gmail_config, 'refresh_minutes'))
        tab.gmail_filter_label.setText(tab._config_str('gmail', gmail_config, 'filter_label'))
        tab.gmail_account_slot.setValue(tab._config_int('gmail', gmail_config, 'account_slot'))
        width_default = gmail_defaults['width']
        width_value = gmail_config.get('width', gmail_config.get('min_width', width_default))
        try:
            tab.gmail_width.setValue(int(width_value))
        except (TypeError, ValueError):
            tab.gmail_width.setValue(int(width_default))
        tab.gmail_font_combo.setCurrentFont(QFont(tab._config_str('gmail', gmail_config, 'font_family')))
        tab.gmail_font_size.setValue(tab._config_int('gmail', gmail_config, 'font_size'))
        tab.gmail_margin.setValue(tab._config_int('gmail', gmail_config, 'margin'))

        tab.gmail_show_sender.setChecked(tab._config_bool('gmail', gmail_config, 'show_sender'))
        tab.gmail_show_subject.setChecked(tab._config_bool('gmail', gmail_config, 'show_subject'))
        tab.gmail_show_envelope.setChecked(tab._config_bool('gmail', gmail_config, 'show_envelope_icon'))
        tab.gmail_show_three_dot.setChecked(tab._config_bool('gmail', gmail_config, 'show_three_dot_menu'))
        tab.gmail_show_refresh_spiral.setChecked(tab._config_bool('gmail', gmail_config, 'show_refresh_spiral'))
        tab.gmail_show_unread_count.setChecked(tab._config_bool('gmail', gmail_config, 'show_unread_count_in_header'))
        tab.gmail_show_header_border.setChecked(tab._config_bool('gmail', gmail_config, 'show_header_border'))
        tab.gmail_show_separators.setChecked(tab._config_bool('gmail', gmail_config, 'show_separators'))
        tab.gmail_show_timestamp.setChecked(tab._config_bool('gmail', gmail_config, 'show_timestamp'))
        tab._set_combo_text(
            tab.gmail_date_display_mode,
            _gmail_date_mode_text(
                tab,
                gmail_config.get('date_display_mode', gmail_defaults['date_display_mode']),
            ),
        )
        tab.gmail_date_display_mode.setEnabled(tab.gmail_show_timestamp.isChecked())
        tab.gmail_group_threads.setChecked(tab._config_bool('gmail', gmail_config, 'group_threads'))
        tab.gmail_auto_title_case.setChecked(tab._config_bool('gmail', gmail_config, 'auto_title_case'))
        tab.gmail_clean_sender_names.setChecked(tab._config_bool('gmail', gmail_config, 'clean_sender_names'))
        tab.gmail_max_sender_words.setValue(tab._config_int('gmail', gmail_config, 'max_sender_words'))
        if 'sender_subject_ratio' in gmail_config:
            ratio_value = tab._config_int(
                'gmail',
                gmail_config,
                'sender_subject_ratio')
        elif 'sender_column_width' in gmail_config:
            legacy_width = tab._config_int('gmail', gmail_config, 'sender_column_width')
            estimated_text_budget = max(80, int(tab.gmail_width.value()) - 80)
            ratio_value = round(legacy_width * 100.0 / estimated_text_budget)
        else:
            ratio_value = int(gmail_defaults['sender_subject_ratio'])
        tab.gmail_sender_subject_ratio.setValue(max(10, min(80, ratio_value)))
        _update_gmail_text_balance_label(tab)
        tab.gmail_max_subject_words.setValue(tab._config_int('gmail', gmail_config, 'max_subject_words'))
        tab.gmail_desaturate.setChecked(tab._config_bool('gmail', gmail_config, 'desaturate_when_no_unread'))

        tab.gmail_show_background.setChecked(tab._config_bool('gmail', gmail_config, 'show_background'))
        opacity_pct = int(round(tab._config_float('gmail', gmail_config, 'bg_opacity') * 100))
        tab.gmail_bg_opacity.setValue(opacity_pct)
        tab.gmail_bg_opacity_label.setText(f"{opacity_pct}%")

        border_opacity_pct = int(round(tab._config_float('gmail', gmail_config, 'border_opacity') * 100))
        tab.gmail_border_opacity.setValue(border_opacity_pct)
        tab.gmail_border_opacity_label.setText(f"{border_opacity_pct}%")

        tab.gmail_separator_thickness.setValue(tab._config_int('gmail', gmail_config, 'separator_thickness'))
        tab.gmail_boundary_separator_thickness.setValue(tab._config_int('gmail', gmail_config, 'boundary_separator_thickness'))

        # Sound settings
        tab.gmail_play_sound.setChecked(tab._config_bool('gmail', gmail_config, 'play_sound_on_new_mail'))
        tab.gmail_sound_file.setText(tab._config_str('gmail', gmail_config, 'sound_file_path'))
        tab.gmail_sound_volume.setValue(tab._config_int('gmail', gmail_config, 'sound_volume_percent'))
        tab.gmail_sound_volume_label.setText(f"{tab.gmail_sound_volume.value()}%")

        # Colors
        color_data = gmail_config.get('color', gmail_defaults['color'])
        tab._gmail_color = QColor(*color_data)
        bg_color_data = gmail_config.get('bg_color', gmail_defaults['bg_color'])
        try:
            tab._gmail_bg_color = QColor(*bg_color_data)
        except Exception:
            tab._gmail_bg_color = tab._color_from_default('gmail', 'bg_color')
        border_color_data = gmail_config.get('border_color', gmail_defaults['border_color'])
        try:
            tab._gmail_border_color = QColor(*border_color_data)
        except Exception:
            tab._gmail_border_color = tab._color_from_default('gmail', 'border_color')
        header_fill_data = gmail_config.get('header_fill_color', gmail_defaults['header_fill_color'])
        tab._gmail_header_fill_color = QColor(*header_fill_data)
        header_text_data = gmail_config.get('header_text_color', gmail_defaults['header_text_color'])
        tab._gmail_header_text_color = QColor(*header_text_data)
        header_border_data = gmail_config.get('header_border_color', gmail_defaults['header_border_color'])
        tab._gmail_header_border_color = QColor(*header_border_data)
        sep_color_data = gmail_config.get('separator_color', gmail_defaults['separator_color'])
        tab._gmail_separator_color = QColor(*sep_color_data)
        bsep_color_data = gmail_config.get('boundary_separator_color', gmail_defaults['boundary_separator_color'])
        tab._gmail_boundary_separator_color = QColor(*bsep_color_data)
        _apply_color('gmail_color_btn', '_gmail_color')
        _apply_color('gmail_separator_color_btn', '_gmail_separator_color')
        _apply_color('gmail_boundary_separator_color_btn', '_gmail_boundary_separator_color')
        _apply_color('gmail_bg_color_btn', '_gmail_bg_color')
        _apply_color('gmail_border_color_btn', '_gmail_border_color')

    _update_gmail_enabled_visibility(tab)
    _update_backend_panels(tab, use_backend=False)
    _queue_gmail_auth_refresh(tab)


def save_gmail_settings(tab: WidgetsTab) -> dict:
    """Return gmail_config dict from current UI state."""
    filter_default = str(_gmail_default(tab, 'filter_label'))
    sound_default = str(_gmail_default(tab, 'sound_file_path'))
    gmail_config = {
        'enabled': tab.gmail_enabled.isChecked(),
        'position': tab.gmail_position.currentText(),
        'limit': clamp_list_capacity(tab.gmail_limit.value(), default=int(_gmail_default(tab, 'limit'))),
        'refresh_minutes': tab.gmail_refresh.value(),
        'filter_label': tab.gmail_filter_label.text().strip() or filter_default,
        'account_slot': str(tab.gmail_account_slot.value()),
        'width': tab.gmail_width.value(),
        'font_family': tab.gmail_font_combo.currentFont().family(),
        'font_size': tab.gmail_font_size.value(),
        'margin': tab.gmail_margin.value(),
        'show_sender': tab.gmail_show_sender.isChecked(),
        'show_subject': tab.gmail_show_subject.isChecked(),
        'show_envelope_icon': tab.gmail_show_envelope.isChecked(),
        'show_three_dot_menu': tab.gmail_show_three_dot.isChecked(),
        'show_refresh_spiral': tab.gmail_show_refresh_spiral.isChecked(),
        'show_unread_count_in_header': tab.gmail_show_unread_count.isChecked(),
        'show_header_border': tab.gmail_show_header_border.isChecked(),
        'show_separators': tab.gmail_show_separators.isChecked(),
        'show_timestamp': tab.gmail_show_timestamp.isChecked(),
        'date_display_mode': _gmail_date_mode_value(tab),
        'group_threads': tab.gmail_group_threads.isChecked(),
        'auto_title_case': tab.gmail_auto_title_case.isChecked(),
        'clean_sender_names': tab.gmail_clean_sender_names.isChecked(),
        'max_sender_words': tab.gmail_max_sender_words.value(),
        'sender_subject_ratio': tab.gmail_sender_subject_ratio.value(),
        'max_subject_words': tab.gmail_max_subject_words.value(),
        'desaturate_when_no_unread': tab.gmail_desaturate.isChecked(),
        'show_background': tab.gmail_show_background.isChecked(),
        'bg_opacity': tab.gmail_bg_opacity.value() / 100.0,
        'color': [tab._gmail_color.red(), tab._gmail_color.green(),
                  tab._gmail_color.blue(), tab._gmail_color.alpha()],
        'bg_color': [tab._gmail_bg_color.red(), tab._gmail_bg_color.green(),
                     tab._gmail_bg_color.blue(), tab._gmail_bg_color.alpha()],
        'border_color': [tab._gmail_border_color.red(), tab._gmail_border_color.green(),
                         tab._gmail_border_color.blue(), tab._gmail_border_color.alpha()],
        'header_fill_color': [tab._gmail_header_fill_color.red(), tab._gmail_header_fill_color.green(),
                              tab._gmail_header_fill_color.blue(), tab._gmail_header_fill_color.alpha()],
        'header_text_color': [tab._gmail_header_text_color.red(), tab._gmail_header_text_color.green(),
                              tab._gmail_header_text_color.blue(), tab._gmail_header_text_color.alpha()],
        'header_border_color': [tab._gmail_header_border_color.red(), tab._gmail_header_border_color.green(),
                                tab._gmail_header_border_color.blue(), tab._gmail_header_border_color.alpha()],
        'border_opacity': tab.gmail_border_opacity.value() / 100.0,
        'separator_thickness': tab.gmail_separator_thickness.value(),
        'boundary_separator_thickness': tab.gmail_boundary_separator_thickness.value(),
        'separator_color': [tab._gmail_separator_color.red(), tab._gmail_separator_color.green(),
                            tab._gmail_separator_color.blue(), tab._gmail_separator_color.alpha()],
        'boundary_separator_color': [tab._gmail_boundary_separator_color.red(), tab._gmail_boundary_separator_color.green(),
                                     tab._gmail_boundary_separator_color.blue(), tab._gmail_boundary_separator_color.alpha()],
        'play_sound_on_new_mail': tab.gmail_play_sound.isChecked(),
        'sound_file_path': tab.gmail_sound_file.text().strip() or sound_default,
        'sound_volume_percent': tab.gmail_sound_volume.value(),
    }
    gmail_config['monitor'] = tab._monitor_value_from_combo('gmail', tab.gmail_monitor_combo)

    return gmail_config
