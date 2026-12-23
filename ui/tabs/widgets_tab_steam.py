"""Steam widget family settings section.

Building or loading this section must not decrypt credentials, scan cache
directories, fetch assets, or submit provider work. It may read one bounded
recent-games cache record on shared IO to label Achievement Pulse choices.
Achievement Pulse, Abandonment Issues, and Friend Pulse are public.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QGraphicsDropShadowEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.steam.abandonment_cache import load_owned_game_choices_from_cache
from core.steam.abandonment_issues import (
    AbandonmentSelection,
    format_appid_list,
    parse_appid_list,
)
from core.steam.achievement_pulse_cache import load_recent_game_titles_from_cache
from core.account_setup.controllers import SteamConnectionController, SteamConnectionStatus
from core.settings.storage_paths import ProfileRef
from core.steam.credentials import (
    get_storage_status,
    normalize_api_key,
    read_credential_metadata,
)
from core.steam.openid import SteamOpenIdLinkSession
from core.threading.manager import ThreadManager
from core.windows.secure_url_launcher import (
    LINK_OPENS_AFTER_SAVER,
    SIGN_IN_NEEDS_USER_DESKTOP,
    on_secure_desktop,
    open_url,
)
from rendering.widget_descriptors import get_widget_position_option_labels
from ui.settings_outside_effects import with_outside_effect_note
from ui.styled_popup import ColorSwatchButton, StyledPopup
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs import shared_styles
from ui.tabs.shared_styles import (
    STATUS_ATTENTION_COLOR,
    STATUS_LABEL_STYLE,
    STATUS_READY_COLOR,
    add_aligned_row,
    add_check_columns,
    add_font_row,
    add_pair_row,
    add_row_note,
    build_bucket_toggle,
    finalize_bucket_body as _finalize_bucket_body,
    fit_group_layout,
    style_group_box,
)
from rendering.quick.widgets.surface_material import (
    SURFACE_MATERIALS,
    SURFACE_MATERIAL_LABELS,
    normalize_pulse_child_surface_mode,
)
from ui.widgets import StyledComboBox, StyledFontComboBox
from ui.widgets.outlined_button import OutlinedButton
from ui.tabs.widget_card_rows import page_around
from ui.tabs.widget_surface_material_row import add_surface_material_row
from rendering.quick.widgets.achievement_pulse_layout import (
    ACHIEVEMENT_CAPSULE_BORDER_RGBA,
    ACHIEVEMENT_CAPSULE_FILL_RGBA,
    ACHIEVEMENT_CAPSULE_FONT_SIZE_MAX,
    ACHIEVEMENT_CAPSULE_FONT_SIZE_MIN,
    ACHIEVEMENT_SQUARE_ARTWORK_MAX,
    ACHIEVEMENT_SQUARE_ARTWORK_MIN,
)
from widgets.steam_abandonment_layout import (
    ABANDONMENT_ACCENT_RGBA,
    ABANDONMENT_ARTWORK_SIZE_MAX,
    ABANDONMENT_ARTWORK_SIZE_MIN,
    normalize_abandonment_artwork_shape,
)

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab


_STEAM_CARD_ORDER: tuple[tuple[str, str, str], ...] = (
    ("steam_progress", "Games You Follow", "Top Right"),
    ("achievement_pulse", "Achievement Pulse", "Middle Right"),
    ("abandonment_issues", "Abandonment Issues", "Bottom Right"),
    ("friend_pulse", "Friend Pulse", "Top Left"),
)
_STEAM_API_KEY_URL = "https://steamcommunity.com/dev/apikey"

STEAM_CONNECT_ID_TIP = with_outside_effect_note("Link SteamID64 through Steam's official OpenID page.")
STEAM_CONNECT_API_KEY_TIP = with_outside_effect_note(
    "Open Steam's key page or explicitly paste a key to Save & Test."
)
STEAM_SAVE_TEST_TIP = with_outside_effect_note("Test the key with Steam, then store it encrypted for this user.")
STEAM_DISCONNECT_TIP = with_outside_effect_note("Remove the saved Steam key, identity and account-private cache.")
STEAM_DISCONNECT_MESSAGE = with_outside_effect_note(
    "Remove the encrypted Steam key, linked identity, and account-private Steam cache for this user?",
    separator="\n\n",
)
_ACHIEVEMENT_SELECTION_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Most Recent", "most_recent"),
    ("Recent #2", "recent_2"),
    ("Recent #3", "recent_3"),
    ("Recent #4", "recent_4"),
    ("Recent #5", "recent_5"),
    ("Custom App ID", "custom"),
)
_ACHIEVEMENT_FIELD_OPTIONS: tuple[tuple[str, str], ...] = (
    ("total", "Show Completion"),
    ("playtime", "Show Playtime"),
    ("previous", "Show Previous Game"),
    ("source", "Show Source"),
    ("selected", "Show Selection"),
)
_ACHIEVEMENT_ARTWORK_SHAPES: tuple[tuple[str, str], ...] = (
    ("Wide", "wide"),
    ("Square", "square"),
    ("Portrait", "portrait"),
)
# (row label, tab attribute, persisted key, tooltip): the pulse ring's and its inner circle's own
# surfaces. They are not card settings; the card keeps the shared Surface Material row.
_ACHIEVEMENT_PULSE_SURFACE_ROWS: tuple[tuple[str, str, str, str], ...] = (
    ("Progress Ring Material:", "achievement_pulse_progress_ring_surface",
     "progress_ring_surface_material",
     "The pulse ring's own surface. Inherit follows the card's material; any other choice "
     "applies to the ring only and never changes the card."),
    ("Progress Circle Material:", "achievement_pulse_progress_circle_surface",
     "progress_circle_surface_material",
     "The material inside the ring when Material Progress Circle is on. Inherit follows "
     "the card's material; any other choice applies to the circle only."),
)
_ABANDONMENT_SELECTION_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Smart Rotation", "smart_rotation"),
    ("Pinned Game", "pinned_game"),
)
_ABANDONMENT_ARTWORK_SHAPES: tuple[tuple[str, str], ...] = (
    ("Portrait", "portrait"),
    ("Wide", "wide"),
)
_FRIEND_PULSE_VIEW_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Avatar Grid", "grid"),
    ("Activity Rows", "rows"),
)
_ABANDONMENT_FIELD_OPTIONS: tuple[tuple[str, str, str], ...] = (
    ("playtime", "Show Total Playtime", "Total owned-library playtime for the selected game."),
    ("achievements", "Show Achievements", "Unlocked and total achievements from a cached successful snapshot."),
    ("last_unlock", "Show Last Unlock", "Time since the latest cached achievement unlock, or No Unlocks when proven."),
    ("last_played", "Show Last Played Date", "Exact UTC date from Steam's verified last-played timestamp."),
    ("archive_class", "Show Backlog Class", "A non-judgmental engagement-depth label derived from playtime and cached achievements."),
    ("queue", "Show Shelf Position", "Selection position within the current eligible backlog."),
    ("source", "Show Source", "Whether the displayed library snapshot came from cache or Steam."),
    ("pinned", "Show Selection Mode", "Whether this game is pinned or selected by Smart Rotation."),
)


def _coerce_rgba_color(value: object, fallback: tuple[int, int, int, int]) -> QColor:
    """Resolve a saved RGBA value without allowing malformed settings into Qt."""

    if isinstance(value, QColor) and value.isValid():
        return QColor(value)
    if isinstance(value, (list, tuple)) and len(value) in {3, 4}:
        try:
            channels = [max(0, min(255, int(channel))) for channel in value]
            if len(channels) == 3:
                channels.append(255)
            return QColor(*channels)
        except (TypeError, ValueError):
            pass
    if isinstance(value, str):
        color = QColor(value)
        if color.isValid():
            return color
    return QColor(*fallback)


def _rgba_payload(color: QColor) -> list[int]:
    return [color.red(), color.green(), color.blue(), color.alpha()]


def _set_achievement_capsule_color(tab: "WidgetsTab", attr_name: str, color: QColor) -> None:
    setattr(tab, attr_name, QColor(color))
    tab._save_settings()


def _set_steam_card_color(tab: "WidgetsTab", attr_name: str, color: QColor) -> None:
    setattr(tab, attr_name, QColor(color))
    tab._save_settings()


def _set_abandonment_accent_color(tab: "WidgetsTab", color: QColor) -> None:
    tab._abandonment_accent_color = QColor(color)
    tab._save_settings()


class _DraggableSteamApiKeyDialog(QDialog):
    """Frameless popup shell that retains normal window drag behavior."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._drag_offset = None

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def _set_connection_status(tab: "WidgetsTab", message: str, *, state: str = "pending") -> None:
    """Update only in-memory UI status; normal settings never hold credentials."""
    colors = {
        "connected": STATUS_READY_COLOR,
        "warning": STATUS_ATTENTION_COLOR,
        "error": "#ed7777",
        "pending": "#d0d0d0",
    }
    label = getattr(tab, "steam_connection_status", None)
    if label is not None:
        label.setText(message)
        label.setStyleSheet(f"{STATUS_LABEL_STYLE} color: {colors.get(state, colors['pending'])};")
    access = getattr(tab, "steam_access_status", None)
    if access is not None:
        ready = state == "connected"
        access.setText("Steam Account Access Is Ready." if ready else "Please Connect Both For Access")
        access.setStyleSheet(f"{STATUS_LABEL_STYLE} color: {STATUS_READY_COLOR if ready else STATUS_ATTENTION_COLOR};")


def _set_connection_checks(tab: "WidgetsTab", *, identity_ready: bool, key_ready: bool) -> None:
    for attr, ready in (
        ("steam_identity_check", identity_ready),
        ("steam_api_key_check", key_ready),
    ):
        label = getattr(tab, attr, None)
        if label is not None:
            label.setText("Connected" if ready else "Not connected")
            label.setStyleSheet(f"{STATUS_LABEL_STYLE} color: {STATUS_READY_COLOR if ready else STATUS_ATTENTION_COLOR};")


def _set_saved_connection_feedback(tab: "WidgetsTab", message: str | None, *, success: bool = False) -> None:
    """Show the one-shot result of the explicit saved-connection check."""
    label = getattr(tab, "steam_saved_connection_feedback", None)
    if label is None:
        return
    if not message:
        label.hide()
        return
    label.setText(message)
    label.setStyleSheet(f"{STATUS_LABEL_STYLE} color: {STATUS_READY_COLOR if success else STATUS_ATTENTION_COLOR};")
    label.show()


def _apply_steam_connection_status(tab: "WidgetsTab", status: SteamConnectionStatus) -> None:
    """Project presentation-neutral controller output into the retained tab controls."""
    _set_connection_checks(tab, identity_ready=status.identity_ready, key_ready=status.key_ready)
    _set_connection_status(tab, status.message, state=status.state)
    if not status.storage_checked:
        for name in ("steam_identity_check", "steam_api_key_check"):
            label = getattr(tab, name, None)
            if label is not None:
                label.setText("Saved (unchecked)")
                label.setStyleSheet(f"{STATUS_LABEL_STYLE} color: {STATUS_ATTENTION_COLOR};")
        access = getattr(tab, "steam_access_status", None)
        if access is not None:
            access.setText("Saved credentials; keyring availability is unchecked.")
    if status.feedback is not None:
        _set_saved_connection_feedback(tab, status.feedback, success=status.feedback_success)


def _steam_storage_profile(tab: "WidgetsTab") -> ProfileRef:
    """Return the one storage reference every Steam operation in this tab uses.

    An isolated SettingsManager supplies its own data root; production uses
    the same canonical resolution as the Steam runtimes that write the cache.
    """
    settings = getattr(tab, "_settings", None)
    get_root = getattr(settings, "get_storage_root", None)
    return get_root() if callable(get_root) else None


def _steam_connection_controller(tab: "WidgetsTab") -> SteamConnectionController:
    profile = _steam_storage_profile(tab)
    return SteamConnectionController(
        lambda status: _apply_steam_connection_status(tab, status),
        storage_status_reader=lambda: get_storage_status(profile=profile),
        profile=profile,
    )


def _hydrate_saved_connection_status(tab: "WidgetsTab") -> None:
    """Hydrate safe persisted status without decrypting or contacting Steam."""

    if getattr(tab, "_steam_storage_status_hydrated", False):
        return
    tab._steam_storage_status_hydrated = True
    _set_saved_connection_feedback(tab, None)
    _steam_connection_controller(tab).inspect_saved_connection(
        getattr(tab, "_steam_pending_profile_identifier", None),
    )


def _get_steam_thread_manager(tab: "WidgetsTab") -> ThreadManager:
    """The app-shared manager: the runtime's, or Settings' own in a CONFIG session."""
    return ThreadManager.require_app_shared()


def _on_steam_check_saved_connection(tab: "WidgetsTab") -> None:
    """Explicitly inspect non-secret DPAPI storage status without decrypting it."""
    _steam_connection_controller(tab).inspect_saved_connection(
        getattr(tab, "_steam_pending_profile_identifier", None), explicit=True,
    )


def _on_steam_connect_id(tab: "WidgetsTab") -> None:
    _set_saved_connection_feedback(tab, None)
    if on_secure_desktop():
        _set_connection_status(tab, SIGN_IN_NEEDS_USER_DESKTOP, state="error")
        return
    popup = StyledPopup(
        tab,
        "Connect Steam ID",
        "SRPSS opens Steam's official sign-in page. Your password never enters SRPSS. "
        "A Steam Guard check is normal, then Steam returns to a temporary local SRPSS callback. "
        "If Steam asks for a website or domain, use <b>localhost</b>.",
        icon_type="info",
        buttons=[("Open Steam", "open"), ("Cancel", "cancel")],
    )
    popup.exec()
    if popup.result_value != "open":
        return
    try:
        session, login_url = _steam_connection_controller(tab).begin_identity_link()
        tab._steam_openid_session = session
        generation = int(getattr(tab, "_steam_connection_generation", 0)) + 1
        tab._steam_connection_generation = generation
        _set_connection_status(tab, "Waiting for Steam identity confirmation in your browser.")
        if not open_url(login_url, prefer_direct=True, source="steam_settings"):
            session.close()
            _set_connection_status(tab, "Could not open the Steam identity page.", state="error")
            return

        def _wait_for_identity():
            return session.wait_for_result()

        def _finished(task_result) -> None:
            def _apply_result() -> None:
                if getattr(tab, "_steam_connection_generation", None) != generation:
                    return
                result = task_result.result if task_result.success else None
                if result is not None and result.success:
                    tab._steam_pending_profile_identifier = result.steam_id64
                    _set_connection_checks(tab, identity_ready=True, key_ready=False)
                    _set_connection_status(tab, result.message, state="pending")
                else:
                    _set_connection_checks(tab, identity_ready=False, key_ready=False)
                    message = getattr(result, "message", "Steam identity connection failed. Please try again.")
                    _set_connection_status(tab, message, state="error")
            ThreadManager.run_on_ui_thread(_apply_result)

        _get_steam_thread_manager(tab).submit_io_task(
            _wait_for_identity,
            task_id=f"steam_openid_link_{generation}",
            callback=_finished,
        )
    except Exception:
        _set_connection_status(tab, "Could not start Steam identity linking. Please try again.", state="error")


def _on_steam_connect_api_key(tab: "WidgetsTab") -> None:
    _set_saved_connection_feedback(tab, None)
    popup = StyledPopup(
        tab,
        "Connect Steam API Key",
        "Steam opens its official Web API key page. A Steam Guard check is normal. "
        "If Steam asks for a website or domain, use <b>localhost</b>.",
        icon_type="info",
        buttons=[("Open Key Page", "open"), ("Paste Key", "paste"), ("Cancel", "cancel")],
    )
    popup.exec()
    if popup.result_value == "open":
        if not open_url(_STEAM_API_KEY_URL, prefer_direct=True, source="steam_settings"):
            _set_connection_status(tab, "Could not open Steam's API key page.", state="error")
            return
        if on_secure_desktop():
            _set_connection_status(tab, LINK_OPENS_AFTER_SAVER)
        _show_api_key_dialog(tab)
    elif popup.result_value == "paste":
        _show_api_key_dialog(tab)


def _show_api_key_dialog(tab: "WidgetsTab") -> None:
    """Show a user-triggered paste surface; never prefill from saved credentials."""
    dialog = _DraggableSteamApiKeyDialog(tab)
    dialog.setObjectName("steamApiKeyDialog")
    dialog.setWindowTitle("Paste Steam API Key")
    dialog.setModal(True)
    dialog.setWindowFlags(
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Dialog
        | Qt.WindowType.WindowStaysOnTopHint
    )
    dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    dialog.setMinimumWidth(430)
    theme = get_active_settings_theme()

    def rgba(token: str) -> str:
        value = theme.color(token)
        return f"rgba({value.r}, {value.g}, {value.b}, {value.a})"

    dialog.setStyleSheet(
        f"""
        #steamApiKeyDialogSurface QLabel {{
            color: {rgba('popup.message.text')};
        }}
        """
    )
    dialog_layout = QVBoxLayout(dialog)
    dialog_layout.setContentsMargins(0, 0, 0, 0)

    # The shared popup body (Settings panel semantics, seam-free border).
    from ui.widgets.continuous_border import PopupSurface
    surface = PopupSurface(dialog)
    surface.setObjectName("steamApiKeyDialogSurface")
    popup_shadow = theme.shadow("popup.dialog")
    shadow = QGraphicsDropShadowEffect(dialog)
    shadow.setBlurRadius(popup_shadow.blur_radius)
    shadow.setColor(QColor(*popup_shadow.color.as_tuple()))
    shadow.setOffset(popup_shadow.offset_x, popup_shadow.offset_y)
    surface.setGraphicsEffect(shadow)
    dialog_layout.addWidget(surface)

    layout = QVBoxLayout(surface)
    layout.setContentsMargins(22, 22, 22, 20)
    layout.setSpacing(12)

    heading = QLabel("Steam Web API Key")
    heading.setStyleSheet(
        f"font-size: 16px; font-weight: 700; "
        f"color: {rgba('popup.title.text')};"
    )
    layout.addWidget(heading)

    message = QLabel(
        "Paste the key from Steam's official page. A Steam Guard check is normal. "
        "If Steam asks for a website or domain, use <b>localhost</b>."
    )
    message.setTextFormat(Qt.TextFormat.RichText)
    shared_styles.bind_shared_styles(
        message,
        "INFO_LABEL_STYLE",
        base_style="",
        trailing_style=" font-size: 13px;",
    )
    message.setWordWrap(True)
    layout.addWidget(message)

    key_field = QLineEdit()
    key_field.setObjectName("steamApiKeyInput")
    # Settings' own input semantics (opaque border: no translucent QSS seams).
    shared_styles.bind_shared_styles(key_field, "SPINBOX_STYLE")
    key_field.setEchoMode(QLineEdit.EchoMode.Normal)
    key_field.setPlaceholderText("Steam Web API key")
    key_field.setMinimumWidth(340)
    layout.addWidget(key_field)

    button_row = QHBoxLayout()
    paste_button = OutlinedButton("Paste Key", role="secondary")
    save_button = OutlinedButton("Save && Test", role="secondary")
    save_button.setToolTip(STEAM_SAVE_TEST_TIP)
    cancel_button = OutlinedButton("Cancel", role="secondary")
    for button in (paste_button, save_button, cancel_button):
        button.setMinimumHeight(32)
    button_row.addWidget(paste_button)
    button_row.addStretch()
    button_row.addWidget(save_button)
    button_row.addWidget(cancel_button)
    layout.addLayout(button_row)

    def _paste_key() -> None:
        key_field.setText(normalize_api_key(QApplication.clipboard().text()))

    def _save_key() -> None:
        normalized_key = normalize_api_key(key_field.text())
        key_field.setText(normalized_key)
        if _submit_steam_credentials(tab, normalized_key):
            dialog.accept()

    paste_button.clicked.connect(_paste_key)
    save_button.clicked.connect(_save_key)
    cancel_button.clicked.connect(dialog.reject)
    dialog.exec()


def _submit_steam_credentials(tab: "WidgetsTab", api_key: str) -> bool:
    """Start validation for a normalized user-entered key and report acceptance."""
    profile_identifier = getattr(tab, "_steam_pending_profile_identifier", None)
    controller = _steam_connection_controller(tab)
    api_key, validation = controller.validate_input(api_key, profile_identifier)
    if not validation.can_test:
        _set_connection_status(tab, validation.message, state="warning")
        return False
    generation = int(getattr(tab, "_steam_connection_generation", 0)) + 1
    tab._steam_connection_generation = generation
    _set_connection_status(tab, "Testing Steam API key before encrypted storage.")
    profile = _steam_storage_profile(tab)

    def _test_and_save() -> SteamConnectionStatus:
        return SteamConnectionController(profile=profile).test_and_save_credentials(
            api_key, profile_identifier
        )

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            if getattr(tab, "_steam_connection_generation", None) != generation:
                return
            status = task_result.result if task_result.success else None
            if isinstance(status, SteamConnectionStatus):
                _apply_steam_connection_status(tab, status)
                return
            _apply_steam_connection_status(tab, SteamConnectionStatus(
                "Steam credential test failed. Your saved connection was left unchanged.",
                "error", True, False,
            ))
        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        _get_steam_thread_manager(tab).submit_io_task(
            _test_and_save,
            task_id=f"steam_credential_test_{generation}",
            callback=_finished,
        )
    except Exception:
        _set_connection_status(tab, "Could not start the Steam credential test.", state="error")
        return False
    return True


def _on_steam_disconnect(tab: "WidgetsTab") -> None:
    _set_saved_connection_feedback(tab, None)
    if not StyledPopup.question(
        tab,
        "Disconnect Steam",
        STEAM_DISCONNECT_MESSAGE,
        yes_text="Disconnect",
        no_text="Cancel",
        default_to_yes=False,
    ):
        return
    generation = int(getattr(tab, "_steam_connection_generation", 0)) + 1
    tab._steam_connection_generation = generation
    _set_connection_status(tab, "Disconnecting Steam and clearing account-private cache.")

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            if getattr(tab, "_steam_connection_generation", None) != generation:
                return
            if task_result.success and isinstance(task_result.result, SteamConnectionStatus):
                tab._steam_pending_profile_identifier = None
                _apply_steam_connection_status(tab, task_result.result)
                _apply_achievement_selection_titles(tab, ())
            else:
                _set_connection_status(tab, "Steam disconnect did not complete. Please try again.", state="error")
        ThreadManager.run_on_ui_thread(_apply_result)

    profile = _steam_storage_profile(tab)
    try:
        _get_steam_thread_manager(tab).submit_io_task(
            lambda: SteamConnectionController(profile=profile).disconnect(),
            task_id=f"steam_disconnect_{generation}",
            callback=_finished,
        )
    except Exception:
        _set_connection_status(tab, "Could not start Steam disconnect.", state="error")


def _aligned_row(parent: QVBoxLayout, label_text: str) -> QHBoxLayout:
    row, _label = add_aligned_row(parent, label_text, wrap=False)
    return row


def _section_config(
    widgets_config: Mapping[str, Any],
    section: str,
) -> Mapping[str, Any]:
    candidate = widgets_config.get(section, {})
    return candidate if isinstance(candidate, Mapping) else {}


def _set_achievement_selection_mode(
    combo: StyledComboBox,
    mode: str,
    *,
    canonical_mode: str | None = None,
) -> None:
    candidates = [mode]
    if canonical_mode is not None and canonical_mode != mode:
        candidates.append(canonical_mode)
    for candidate in candidates:
        for index in range(combo.count()):
            if combo.itemData(index) == candidate:
                combo.setCurrentIndex(index)
                return
    raise ValueError(
        f"Achievement selection mode is not represented by the UI: "
        f"value={mode!r} canonical={canonical_mode!r}"
    )


def _achievement_selection_label(mode: str, recent_titles: tuple[str, ...]) -> str:
    base_labels = {value: label for label, value in _ACHIEVEMENT_SELECTION_OPTIONS}
    base = base_labels.get(mode, mode)
    if mode == "custom" or mode not in {"most_recent", "recent_2", "recent_3", "recent_4", "recent_5"}:
        return base
    index = 0 if mode == "most_recent" else int(mode.rsplit("_", 1)[-1]) - 1
    if 0 <= index < len(recent_titles) and recent_titles[index]:
        return f"{base} ({recent_titles[index]})"
    return base


def _apply_achievement_selection_titles(tab: "WidgetsTab", recent_titles: tuple[str, ...]) -> None:
    combo = getattr(tab, "achievement_pulse_selection_mode", None)
    if combo is None:
        return
    blocker = QSignalBlocker(combo)
    try:
        for index in range(combo.count()):
            mode = str(combo.itemData(index) or "")
            combo.setItemText(index, _achievement_selection_label(mode, recent_titles))
    finally:
        del blocker


def _hydrate_achievement_selection_titles(tab: "WidgetsTab") -> None:
    """Hydrate recent choice names from one cache record without blocking Settings."""

    generation = int(getattr(tab, "_steam_recent_titles_generation", 0)) + 1
    tab._steam_recent_titles_generation = generation
    profile = _steam_storage_profile(tab)

    def _read_titles() -> tuple[str, ...]:
        metadata = read_credential_metadata(profile=profile)
        if metadata is None:
            return ()
        return load_recent_game_titles_from_cache(
            profile_key=metadata.profile_cache_key,
            profile=profile,
        )

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            if getattr(tab, "_steam_recent_titles_generation", None) != generation:
                return
            titles = task_result.result if task_result.success else ()
            _apply_achievement_selection_titles(tab, tuple(titles or ()))

        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        _get_steam_thread_manager(tab).submit_io_task(
            _read_titles,
            task_id=f"steam_recent_selection_titles_{generation}",
            callback=_finished,
        )
    except Exception:
        _apply_achievement_selection_titles(tab, ())


def _set_abandonment_pinned_appid(combo: StyledComboBox, appid: int | None) -> None:
    for index in range(combo.count()):
        if combo.itemData(index) == appid:
            combo.setCurrentIndex(index)
            return
    if appid:
        combo.addItem(f"App {appid}", appid)
        combo.setCurrentIndex(combo.count() - 1)
    else:
        combo.setCurrentIndex(0)


def _apply_abandonment_library_choices(
    tab: "WidgetsTab",
    choices: tuple[tuple[int, str], ...],
) -> None:
    combo = getattr(tab, "abandonment_issues_pinned_game", None)
    if combo is None:
        return
    selected = combo.currentData()
    if not selected:
        selected = getattr(tab, "_abandonment_pending_pinned_appid", None)
    blocker = QSignalBlocker(combo)
    try:
        combo.clear()
        combo.addItem("Not set", None)
        for appid, title in choices:
            combo.addItem(title, appid)
        _set_abandonment_pinned_appid(combo, int(selected) if selected else None)
    finally:
        del blocker


def _hydrate_abandonment_library_choices(tab: "WidgetsTab") -> None:
    """Populate the pin picker from one bounded cache read only."""

    generation = int(getattr(tab, "_steam_library_choices_generation", 0)) + 1
    tab._steam_library_choices_generation = generation
    profile = _steam_storage_profile(tab)

    def _read_choices() -> tuple[tuple[int, str], ...]:
        metadata = read_credential_metadata(profile=profile)
        if metadata is None:
            return ()
        return load_owned_game_choices_from_cache(
            profile_key=metadata.profile_cache_key,
            profile=profile,
        )

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            if getattr(tab, "_steam_library_choices_generation", None) != generation:
                return
            choices = task_result.result if task_result.success else ()
            _apply_abandonment_library_choices(tab, tuple(choices or ()))

        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        _get_steam_thread_manager(tab).submit_io_task(
            _read_choices,
            task_id=f"steam_abandonment_library_choices_{generation}",
            callback=_finished,
        )
    except Exception:
        _apply_abandonment_library_choices(tab, ())


def _update_abandonment_controls(tab: "WidgetsTab") -> None:
    mode = getattr(tab, "abandonment_issues_selection_mode", None)
    pinned = getattr(tab, "abandonment_issues_pinned_game", None)
    show_artwork = getattr(tab, "abandonment_issues_show_artwork", None)
    shape = getattr(tab, "abandonment_issues_artwork_shape", None)
    artwork_size = getattr(tab, "abandonment_issues_artwork_size", None)
    guilt = getattr(tab, "abandonment_issues_guilt_desaturater", None)
    guilt_strength = getattr(tab, "abandonment_issues_guilt_desaturation_strength", None)
    pinned_mode = mode is not None and str(mode.currentData() or "") == "pinned_game"
    if pinned is not None:
        pinned.setEnabled(pinned_mode)
    artwork_enabled = bool(show_artwork is not None and show_artwork.isChecked())
    if shape is not None:
        tab._set_custom_lock_aware_enabled(shape, artwork_enabled)
    if artwork_size is not None:
        tab._set_custom_lock_aware_enabled(artwork_size, artwork_enabled)
    if guilt is not None:
        guilt.setEnabled(artwork_enabled)
    if guilt_strength is not None:
        guilt_strength.setEnabled(
            artwork_enabled and guilt is not None and guilt.isChecked()
        )


def _current_abandonment_selection(tab: "WidgetsTab") -> AbandonmentSelection:
    pinned_data = tab.abandonment_issues_pinned_game.currentData()
    return AbandonmentSelection(
        mode=str(tab._combo_data_or_widget_default("abandonment_issues", "selection_mode", tab.abandonment_issues_selection_mode)),
        pinned_appid=int(pinned_data) if pinned_data else None,
        minimum_playtime_minutes=int(tab.abandonment_issues_minimum_playtime_minutes.value()),
        preferred_max_playtime_minutes=(
            int(tab.abandonment_issues_preferred_max_playtime_hours.value()) * 60
        ),
        preferred_max_unlocked_achievements=int(
            tab.abandonment_issues_preferred_max_unlocked_achievements.value()
        ),
        minimum_inactivity_days=int(tab.abandonment_issues_minimum_inactivity_weeks.value()) * 7,
        preferred_minimum_inactivity_days=(
            int(tab.abandonment_issues_preferred_minimum_inactivity_weeks.value()) * 7
        ),
        never_show_appids=parse_appid_list(tab.abandonment_issues_never_show_appids.text()),
    )


def _on_abandonment_manual_refresh(tab: "WidgetsTab") -> None:
    """Run an explicit user-requested library refresh on the shared IO manager."""

    button = tab.abandonment_issues_refresh_btn
    status = tab.abandonment_issues_refresh_status
    button.setEnabled(False)
    status.setText("Refreshing the Steam library...")
    status.setStyleSheet(STATUS_LABEL_STYLE)
    generation = int(getattr(tab, "_steam_abandonment_refresh_generation", 0)) + 1
    tab._steam_abandonment_refresh_generation = generation
    selection = _current_abandonment_selection(tab)
    refresh_minutes = int(tab.steam_refresh_minutes.value())
    profile = _steam_storage_profile(tab)

    def _refresh():
        from core.steam.abandonment_cache import refresh_abandonment_cache
        from core.steam.credentials import SteamCredentialError, load_credentials

        try:
            credential = load_credentials(profile=profile)
        except SteamCredentialError:
            return None
        if credential is None:
            return None
        return refresh_abandonment_cache(
            credential=credential,
            selection=selection,
            force=True,
            refresh_interval_minutes=refresh_minutes,
            profile=profile,
        )

    def _finished(task_result) -> None:
        def _apply_result() -> None:
            if getattr(tab, "_steam_abandonment_refresh_generation", None) != generation:
                return
            button.setEnabled(True)
            outcome = task_result.result if task_result.success else None
            if outcome is not None and outcome.snapshot.owned_result.ok:
                status.setText("Steam library refreshed successfully.")
                status.setStyleSheet(f"{STATUS_LABEL_STYLE} color: #72d696;")
                _hydrate_abandonment_library_choices(tab)
                return
            status.setText("Library refresh needs a working Steam connection or visible game details.")
            status.setStyleSheet(f"{STATUS_LABEL_STYLE} color: #efad5a;")

        ThreadManager.run_on_ui_thread(_apply_result)

    try:
        _get_steam_thread_manager(tab).submit_io_task(
            _refresh,
            task_id=f"steam_abandonment_manual_refresh_{generation}",
            callback=_finished,
        )
    except Exception:
        button.setEnabled(True)
        status.setText("Could not start the Steam library refresh.")
        status.setStyleSheet(f"{STATUS_LABEL_STYLE} color: #ed7777;")


def _set_combo_data(
    combo: StyledComboBox,
    value: str,
    *,
    canonical_value: str | None = None,
) -> None:
    """Select combo data, repairing only to an explicit canonical value."""

    candidates = [value]
    if canonical_value is not None and canonical_value != value:
        candidates.append(canonical_value)
    for candidate in candidates:
        for index in range(combo.count()):
            if combo.itemData(index) == candidate:
                combo.setCurrentIndex(index)
                return
    raise ValueError(
        f"Steam Settings combo cannot represent value={value!r} "
        f"canonical={canonical_value!r}"
    )


def _update_achievement_artwork_controls(tab: "WidgetsTab") -> None:
    shape = getattr(tab, "achievement_pulse_artwork_shape", None)
    size = getattr(tab, "achievement_pulse_square_artwork_size", None)
    visible = getattr(tab, "achievement_pulse_show_artwork", None)
    if shape is not None and visible is not None:
        artwork_enabled = bool(visible.isChecked())
        tab._set_custom_lock_aware_enabled(shape, artwork_enabled)
        if size is not None:
            tab._set_custom_lock_aware_enabled(
                size,
                artwork_enabled
                and str(tab._combo_data_or_widget_default("achievement_pulse", "artwork_shape", shape)) in {"square", "portrait"},
            )


def _update_achievement_latest_controls(tab: "WidgetsTab") -> None:
    count = getattr(tab, "achievement_pulse_latest_unlock_count", None)
    artwork = getattr(tab, "achievement_pulse_show_latest_artwork", None)
    visible = getattr(tab, "achievement_pulse_show_latest", None)
    if count is not None and visible is not None:
        count.setEnabled(visible.isChecked())
    if artwork is not None and visible is not None:
        artwork.setEnabled(visible.isChecked())


def _update_achievement_capsule_style_controls(tab: "WidgetsTab") -> None:
    """Keep capsule-only controls dormant while ledger Shelf Style is active."""

    shelf = getattr(tab, "achievement_pulse_shelf_style", None)
    pulse = getattr(tab, "achievement_pulse_progress_pulse", None)
    shelf_enabled = bool(shelf is not None and shelf.isChecked())
    pulse_enabled = bool(pulse is not None and pulse.isChecked())
    ring_material = getattr(tab, "achievement_pulse_progress_circle_material", None)
    if ring_material is not None:
        ring_material.setEnabled(pulse_enabled)
    ring_surface = getattr(tab, "achievement_pulse_progress_ring_surface", None)
    if ring_surface is not None:
        ring_surface.setEnabled(pulse_enabled)
    circle_surface = getattr(tab, "achievement_pulse_progress_circle_surface", None)
    if circle_surface is not None:
        circle_surface.setEnabled(
            pulse_enabled and bool(ring_material is not None and ring_material.isChecked())
        )
    fill = getattr(tab, "achievement_pulse_capsule_fill_color_btn", None)
    doubled = getattr(tab, "achievement_pulse_double_capsules", None)
    if fill is not None:
        # Shelf rows do not consume capsule fill, but the Progress Pulse circle
        # still does when both presentation options are enabled.
        fill.setEnabled(not shelf_enabled or pulse_enabled)
    if doubled is not None:
        doubled.setEnabled(not shelf_enabled)


def _update_steam_enabled_visibility(tab: "WidgetsTab") -> None:
    enabled = getattr(tab, "steam_enabled", None) and tab.steam_enabled.isChecked()
    container = getattr(tab, "_steam_controls_container", None)
    if container is not None:
        container.setVisible(bool(enabled))


def _build_card_subbucket(
    tab: "WidgetsTab",
    parent_layout: QVBoxLayout,
    card_key: str,
    bucket_key: str,
    label: str,
) -> tuple[object, QWidget, QVBoxLayout]:
    state_key = f"{card_key}_{bucket_key}"
    toggle, body, layout = build_bucket_toggle(
        parent_layout,
        label,
        expanded=tab.get_widget_bucket_state("steam", state_key),
        on_toggle=lambda checked, key=state_key: tab.set_widget_bucket_state(
            "steam", key, checked
        ),
        defer_initial_visibility=True,
    )
    return toggle, body, layout


def _build_card_group(
    tab: "WidgetsTab",
    parent_layout: QVBoxLayout,
    key: str,
    label: str,
    fallback_position: str,
    *,
    visible: bool = True,
) -> None:
    toggle, body, card_layout = build_bucket_toggle(
        parent_layout,
        label,
        expanded=tab.get_widget_bucket_state("steam", key),
        on_toggle=lambda checked, bucket=key: tab.set_widget_bucket_state("steam", bucket, checked),
        defer_initial_visibility=True,
    )

    enabled_attr = f"{key}_enabled"
    position_attr = f"{key}_position"
    monitor_attr = f"{key}_monitor_combo"
    font_family_attr = f"{key}_font_family"
    font_attr = f"{key}_font_size"
    status_attr = f"{key}_stack_status"

    enabled = QCheckBox(f"Enable {label}")
    enabled.setProperty("circleIndicator", True)
    enabled.setToolTip(f"Show the {label} card.")
    enabled.setChecked(tab._default_bool(key, "enabled"))
    enabled.stateChanged.connect(tab._save_settings)
    enabled.stateChanged.connect(tab._update_stack_status)
    setattr(tab, enabled_attr, enabled)
    card_layout.addWidget(enabled)

    layout_toggle, layout_body, layout = _build_card_subbucket(
        tab,
        card_layout,
        key,
        "layout",
        "Layout",
    )

    position_half, display_half = add_pair_row(layout)
    position_row = _aligned_row(position_half, "Position:")
    position = StyledComboBox()
    position.addItems(list(get_widget_position_option_labels(key)))
    position.currentTextChanged.connect(tab._save_settings)
    position.currentTextChanged.connect(tab._update_stack_status)
    tab._set_combo_text(position, tab._default_str(key, "position"))
    setattr(tab, position_attr, position)
    position_row.addWidget(position)
    position_row.addStretch()

    display_row = _aligned_row(display_half, "Display:")
    monitor = StyledComboBox(size_variant="compact")
    monitor.addItems(["ALL", "1", "2", "3"])
    monitor.currentTextChanged.connect(tab._save_settings)
    monitor.currentTextChanged.connect(tab._update_stack_status)
    tab._set_combo_text(monitor, str(tab._widget_default(key, "monitor")))
    setattr(tab, monitor_attr, monitor)
    display_row.addWidget(monitor)
    display_row.addStretch()

    status = QLabel("")
    status.setStyleSheet(STATUS_LABEL_STYLE)
    setattr(tab, status_attr, status)
    add_row_note(layout, status)

    if key == "friend_pulse":
        view_half, capacity_half = add_pair_row(layout)
        view_row = _aligned_row(view_half, "View:")
        view_mode = StyledComboBox()
        for view_label, view_value in _FRIEND_PULSE_VIEW_OPTIONS:
            view_mode.addItem(view_label, view_value)
        _set_combo_data(view_mode, str(tab._widget_default(key, "view_mode")))
        view_mode.setToolTip(
            "Avatar Grid dynamically spaces the visible friends; Activity Rows uses a compact list. Privacy Mode still owns names and avatars."
        )
        view_mode.currentIndexChanged.connect(tab._save_settings)
        tab.friend_pulse_view_mode = view_mode
        view_row.addWidget(view_mode)
        view_row.addStretch()

        capacity_row = _aligned_row(capacity_half, "Visible Friends:")
        visible_capacity = QSpinBox()
        visible_capacity.setRange(1, 24)
        visible_capacity.setValue(tab._default_int(key, "visible_row_capacity"))
        visible_capacity.setToolTip(
            "Number of friend slots visible without scrolling. Every online friend "
            "remains in the roster; offline friends fill unused leading slots."
        )
        visible_capacity.valueChanged.connect(tab._save_settings)
        tab.friend_pulse_visible_row_capacity = visible_capacity
        capacity_row.addWidget(visible_capacity)
        capacity_row.addStretch()

    if key == "steam_progress":
        cap_row = _aligned_row(layout, "Visible News Stories:")
        cap = QSpinBox()
        cap.setRange(1, 8)
        cap.setValue(tab._default_int(key, "story_cap"))
        cap.setToolTip("Maximum displayed stories. Additional source stories remain available and X/Y reflow may show fewer without refetching.")
        cap.valueChanged.connect(tab._save_settings)
        tab.steam_progress_story_cap = cap
        cap_row.addWidget(cap)
        cap_row.addStretch()

    _finalize_bucket_body(layout_toggle, layout_body)
    appearance_toggle, appearance_body, appearance_layout = _build_card_subbucket(
        tab,
        card_layout,
        key,
        "appearance",
        "Appearance",
    )
    add_surface_material_row(tab, _aligned_row(appearance_layout, "Surface Material:"), key)
    if key in {"achievement_pulse", "abandonment_issues"}:
        content_toggle, content_body, content_layout = _build_card_subbucket(
            tab,
            card_layout,
            key,
            "content",
            "Content",
        )

    font_size = QSpinBox()
    font_size.setRange(8, 40)
    font_size.setSuffix(" px")
    font_size.setValue(tab._default_int(key, "font_size"))
    font_size.valueChanged.connect(tab._save_settings)
    setattr(tab, font_attr, font_size)
    font_family = StyledFontComboBox(size_variant="hero")
    font_family.setCurrentFont(QFont(tab._default_str(key, "font_family")))
    font_family.currentFontChanged.connect(tab._save_settings)
    setattr(tab, font_family_attr, font_family)
    add_font_row(appearance_layout, font_size, font_family)

    if key == "steam_progress":
        art = QCheckBox("Show Game Artwork")
        art.setProperty("circleIndicator", True)
        art.setChecked(tab._default_bool(key, "show_artwork"))
        art.stateChanged.connect(tab._save_settings)
        tab.steam_progress_show_artwork = art
        shown_parts = add_check_columns(appearance_layout)
        shown_parts.addWidget(art)
        refresh_frame = QCheckBox("Frame Around Refresh Control")
        refresh_frame.setProperty("circleIndicator", True)
        refresh_frame.setChecked(tab._default_bool(key, "show_refresh_frame"))
        refresh_frame.stateChanged.connect(tab._save_settings)
        tab.steam_progress_show_refresh_frame = refresh_frame
        shown_parts.addWidget(refresh_frame)
        shape_row = _aligned_row(appearance_layout, "Artwork Shape:")
        shape = StyledComboBox()
        for name, value in (("Wide", "wide"), ("Square", "square"), ("Portrait", "portrait")):
            shape.addItem(name, value)
        _set_combo_data(shape, str(tab._widget_default(key, "artwork_shape")))
        shape.currentIndexChanged.connect(tab._save_settings)
        tab.steam_progress_artwork_shape = shape
        shape_row.addWidget(shape)
        shape_row.addStretch()
        align_half, limit_half = add_pair_row(appearance_layout)
        headline_row = _aligned_row(align_half, "Headline Alignment:")
        align = StyledComboBox()
        for name, value in (("Left", "left"), ("Center", "center"), ("Right", "right")):
            align.addItem(name, value)
        _set_combo_data(align, str(tab._widget_default(key, "headline_alignment")))
        align.currentIndexChanged.connect(tab._save_settings)
        tab.steam_progress_headline_alignment = align
        headline_row.addWidget(align)
        headline_row.addStretch()
        trunc_row = _aligned_row(limit_half, "Headline Limit:")
        trunc = QSpinBox()
        trunc.setRange(48, 300)
        trunc.setSuffix(" letters")
        trunc.setValue(tab._default_int(key, "headline_truncation_chars"))
        trunc.valueChanged.connect(tab._save_settings)
        tab.steam_progress_headline_truncation_chars = trunc
        trunc_row.addWidget(trunc)
        trunc_row.addStretch()

    if key == "friend_pulse":
        show_names = QCheckBox("Show Names under Avatars")
        show_names.setProperty("circleIndicator", True)
        show_names.setChecked(tab._default_bool(key, "show_names"))
        show_names.setToolTip(
            "Show privacy-permitted friend names centered below each avatar in "
            "Avatar Grid view. Strict privacy remains anonymous."
        )
        show_names.stateChanged.connect(tab._save_settings)
        tab.friend_pulse_show_names = show_names
        names_half, name_size_half = add_pair_row(appearance_layout)
        names_half.addWidget(show_names)

        name_font_row = _aligned_row(name_size_half, "Name Font Size:")
        name_font_size = QSpinBox()
        name_font_size.setRange(8, 18)
        name_font_size.setSuffix(" px")
        name_font_size.setValue(tab._default_int(key, "name_font_size"))
        name_font_size.setToolTip("Friend-name size in Avatar Grid view.")
        name_font_size.valueChanged.connect(tab._save_settings)
        tab.friend_pulse_name_font_size = name_font_size
        name_font_row.addWidget(name_font_size)
        name_font_row.addStretch()

        show_online_count = QCheckBox("Show Friends Online Count")
        show_online_count.setProperty("circleIndicator", True)
        show_online_count.setChecked(tab._default_bool(key, "show_online_count"))
        show_online_count.setToolTip(
            "Show X FRIENDS ONLINE in the top-right Friend Pulse summary area."
        )
        show_online_count.stateChanged.connect(tab._save_settings)
        tab.friend_pulse_show_online_count = show_online_count
        appearance_layout.addWidget(show_online_count)

    if key in {"achievement_pulse", "abandonment_issues"}:
        # Keep legacy persisted values load/save-compatible until the explicit
        # Themes -> Style Overrides reset is run, but expose no family-specific
        # header colour controls. Runtime theme projection treats default-valued
        # fields as Inherit.
        header_fill_fallback = (11, 16, 22, 230)
        header_text_fallback = (255, 255, 255, 230)
        header_border_fallback = (229, 237, 244, 216)
        setattr(
            tab, f"_{key}_header_fill_color",
            _coerce_rgba_color(
                tab._widget_default(key, "header_fill_color"),
                header_fill_fallback,
            ),
        )
        setattr(
            tab, f"_{key}_header_text_color",
            _coerce_rgba_color(
                tab._widget_default(key, "header_text_color"),
                header_text_fallback,
            ),
        )
        setattr(
            tab, f"_{key}_header_border_color",
            _coerce_rgba_color(
                tab._widget_default(key, "header_border_color"),
                header_border_fallback,
            ),
        )

    if key == "achievement_pulse":
        selection_row = _aligned_row(content_layout, "Game Selection:")
        selection_mode = StyledComboBox()
        for label_text, mode in _ACHIEVEMENT_SELECTION_OPTIONS:
            selection_mode.addItem(label_text, mode)
        selection_mode.currentIndexChanged.connect(tab._save_settings)
        _set_achievement_selection_mode(
            selection_mode,
            str(tab._widget_default(key, "selection_mode")),
        )
        tab.achievement_pulse_selection_mode = selection_mode
        selection_row.addWidget(selection_mode)
        selection_row.addStretch()

        appid_row = _aligned_row(content_layout, "Custom App ID:")
        custom_appid = QSpinBox()
        custom_appid.setRange(0, 2_147_483_647)
        custom_appid.setSpecialValueText("Not set")
        custom_appid.valueChanged.connect(tab._save_settings)
        try:
            custom_appid.setValue(int(tab._widget_default(key, "custom_appid") or 0))
        except Exception:
            custom_appid.setValue(0)
        tab.achievement_pulse_custom_appid = custom_appid
        appid_row.addWidget(custom_appid)
        appid_row.addStretch()

        artwork_row = _aligned_row(appearance_layout, "Artwork:")
        show_artwork = QCheckBox("Show Artwork")
        show_artwork.setProperty("circleIndicator", True)
        show_artwork.setChecked(tab._default_bool(key, "show_artwork"))
        show_artwork.stateChanged.connect(tab._save_settings)
        show_artwork.stateChanged.connect(lambda _state: _update_achievement_artwork_controls(tab))
        tab.achievement_pulse_show_artwork = show_artwork
        artwork_row.addWidget(show_artwork)
        artwork_row.addStretch()

        shape_half, artwork_width_half = add_pair_row(appearance_layout)
        artwork_shape_row = _aligned_row(shape_half, "Artwork Shape:")
        artwork_shape = StyledComboBox()
        for shape_label, shape_value in _ACHIEVEMENT_ARTWORK_SHAPES:
            artwork_shape.addItem(shape_label, shape_value)
        _set_combo_data(artwork_shape, str(tab._widget_default(key, "artwork_shape")))
        artwork_shape.currentIndexChanged.connect(tab._save_settings)
        artwork_shape.currentIndexChanged.connect(lambda _index: _update_achievement_artwork_controls(tab))
        tab.achievement_pulse_artwork_shape = artwork_shape
        artwork_shape_row.addWidget(artwork_shape)
        artwork_shape_row.addStretch()

        artwork_size_row = _aligned_row(artwork_width_half, "Artwork Width:")
        square_artwork_size = QSpinBox()
        square_artwork_size.setRange(
            ACHIEVEMENT_SQUARE_ARTWORK_MIN,
            ACHIEVEMENT_SQUARE_ARTWORK_MAX,
        )
        square_artwork_size.setSuffix(" px")
        square_artwork_size.setValue(
            tab._default_int(key, "square_artwork_size")
        )
        square_artwork_size.setAccelerated(True)
        square_artwork_size.valueChanged.connect(tab._save_settings)
        tab.achievement_pulse_square_artwork_size = square_artwork_size
        artwork_size_row.addWidget(square_artwork_size)
        artwork_size_row.addStretch()
        _update_achievement_artwork_controls(tab)

        progress_pulse = QCheckBox("Progress Pulse")
        progress_pulse.setProperty("circleIndicator", True)
        progress_pulse.setToolTip(
            "Replace the Total percentage capsule with a circular progress display. "
            "When the numeric percentage changes on an existing refresh/update, the "
            "circle and number gently pulse once; unchanged values stay completely idle."
        )
        progress_pulse.setChecked(tab._default_bool(key, "progress_pulse"))
        progress_pulse.stateChanged.connect(tab._save_settings)
        progress_pulse.stateChanged.connect(
            lambda _state: _update_achievement_capsule_style_controls(tab)
        )
        tab.achievement_pulse_progress_pulse = progress_pulse
        pulse_and_circle = add_check_columns(appearance_layout)
        pulse_and_circle.addWidget(progress_pulse)

        ring_material = QCheckBox("Material Progress Circle")
        ring_material.setProperty("circleIndicator", True)
        ring_material.setToolTip(
            "Adds the card's active theme material to the progress circle's inside, as an option. "
            "The ring itself always follows the card's material, tinted by its colour; "
            "the percentage and pulse remain unchanged. "
            "Normal cards keep the original fill and ring; no separate backdrop is captured."
        )
        ring_material.setChecked(tab._default_bool(key, "progress_circle_material"))
        ring_material.stateChanged.connect(tab._save_settings)
        ring_material.stateChanged.connect(
            lambda _state: _update_achievement_capsule_style_controls(tab)
        )
        tab.achievement_pulse_progress_circle_material = ring_material
        pulse_and_circle.addWidget(ring_material)

        # The ring and, separately, its inside are their own surfaces; the card's
        # material stays with the shared Surface Material row above.
        for half, (label_text, attr_name, payload_key, tooltip) in zip(
                add_pair_row(appearance_layout), _ACHIEVEMENT_PULSE_SURFACE_ROWS, strict=True):
            surface_row = _aligned_row(half, label_text)
            surface_combo = StyledComboBox()
            surface_combo.addItem("Inherit", "inherit")
            for material in SURFACE_MATERIALS:
                surface_combo.addItem(SURFACE_MATERIAL_LABELS[material], material)
            surface_combo.setToolTip(tooltip)
            surface_combo.setObjectName(f"achievementPulse_{payload_key}")
            _set_combo_data(surface_combo, str(tab._widget_default(key, payload_key)))
            surface_combo.currentIndexChanged.connect(tab._save_settings)
            setattr(tab, attr_name, surface_combo)
            surface_row.addWidget(surface_combo)
            surface_row.addStretch()

        shelf_style = QCheckBox("Shelf Style")
        shelf_style.setProperty("circleIndicator", True)
        shelf_style.setToolTip(
            "Render supporting Achievement Pulse fields using the compact Abandonment-style "
            "ledger shelf instead of rounded capsules. Capsule-only choices are retained "
            "and become active again when Shelf Style is disabled."
        )
        shelf_style.setChecked(tab._default_bool(key, "shelf_style"))
        shelf_style.stateChanged.connect(tab._save_settings)
        shelf_style.stateChanged.connect(lambda _state: _update_achievement_capsule_style_controls(tab))
        tab.achievement_pulse_shelf_style = shelf_style
        appearance_layout.addWidget(shelf_style)

        fill_half, border_half = add_pair_row(appearance_layout)
        capsule_fill_row = _aligned_row(fill_half, "Capsule Fill:")
        tab._achievement_capsule_fill_color = _coerce_rgba_color(
            tab._widget_default(key, "capsule_fill_color"),
            ACHIEVEMENT_CAPSULE_FILL_RGBA,
        )
        tab.achievement_pulse_capsule_fill_color_btn = ColorSwatchButton(
            tab._achievement_capsule_fill_color,
            title="Choose Achievement Capsule Fill Colour",
            show_alpha=True,
        )
        tab.achievement_pulse_capsule_fill_color_btn.color_changed.connect(
            lambda color: _set_achievement_capsule_color(tab, "_achievement_capsule_fill_color", color)
        )
        capsule_fill_row.addWidget(tab.achievement_pulse_capsule_fill_color_btn)
        capsule_fill_row.addStretch()

        capsule_border_row = _aligned_row(border_half, "Capsule Border:")
        tab._achievement_capsule_border_color = _coerce_rgba_color(
            tab._widget_default(key, "capsule_border_color"),
            ACHIEVEMENT_CAPSULE_BORDER_RGBA,
        )
        tab.achievement_pulse_capsule_border_color_btn = ColorSwatchButton(
            tab._achievement_capsule_border_color,
            title="Choose Achievement Capsule Border Colour",
            show_alpha=True,
        )
        tab.achievement_pulse_capsule_border_color_btn.color_changed.connect(
            lambda color: _set_achievement_capsule_color(tab, "_achievement_capsule_border_color", color)
        )
        capsule_border_row.addWidget(tab.achievement_pulse_capsule_border_color_btn)
        capsule_border_row.addStretch()

        double_capsule = QCheckBox("Enable Double Capsules")
        double_capsule.setProperty("circleIndicator", True)
        double_capsule.setToolTip(
            "Give every displayed supporting field a centered label capsule and a separate value capsule."
        )
        double_capsule.setChecked(tab._default_bool(key, "double_capsules"))
        double_capsule.stateChanged.connect(tab._save_settings)
        tab.achievement_pulse_double_capsules = double_capsule
        appearance_layout.addWidget(double_capsule)

        capsule_font_row = _aligned_row(appearance_layout, "Capsule Font Size:")
        capsule_font_size = QSpinBox()
        capsule_font_size.setRange(
            ACHIEVEMENT_CAPSULE_FONT_SIZE_MIN,
            ACHIEVEMENT_CAPSULE_FONT_SIZE_MAX,
        )
        capsule_font_size.setSuffix(" px")
        capsule_font_size.setValue(
            tab._default_int(
                key,
                "capsule_font_size")
        )
        capsule_font_size.setToolTip(
            "Capsule label/value text size. The authored card and capsule rails grow as needed."
        )
        capsule_font_size.valueChanged.connect(tab._save_settings)
        tab.achievement_pulse_capsule_font_size = capsule_font_size
        capsule_font_row.addWidget(capsule_font_size)
        capsule_font_row.addStretch()
        _update_achievement_capsule_style_controls(tab)

        latest_row = _aligned_row(content_layout, "Latest Unlocks:")
        show_latest = QCheckBox("Show Latest Unlocks")
        show_latest.setProperty("circleIndicator", True)
        show_latest.setChecked(tab._default_bool(key, "show_latest"))
        show_latest.stateChanged.connect(tab._save_settings)
        show_latest.stateChanged.connect(lambda _state: _update_achievement_latest_controls(tab))
        tab.achievement_pulse_show_latest = show_latest
        latest_row.addWidget(show_latest)
        latest_count = QSpinBox()
        latest_count.setRange(1, 5)
        latest_count.setValue(tab._default_int(key, "latest_unlock_count"))
        latest_count.valueChanged.connect(tab._save_settings)
        tab.achievement_pulse_latest_unlock_count = latest_count
        latest_row.addWidget(latest_count)
        latest_row.addStretch()

        latest_artwork_row = _aligned_row(content_layout, "Latest Artwork:")
        show_latest_artwork = QCheckBox("Show Latest Achievement Artwork")
        show_latest_artwork.setProperty("circleIndicator", True)
        show_latest_artwork.setToolTip(
            "Show the newest unlocked achievement's 40px Steam icon when its schema provides one."
        )
        show_latest_artwork.setChecked(
            tab._default_bool(key, "show_latest_achievement_artwork")
        )
        show_latest_artwork.stateChanged.connect(tab._save_settings)
        tab.achievement_pulse_show_latest_artwork = show_latest_artwork
        latest_artwork_row.addWidget(show_latest_artwork)
        latest_artwork_row.addStretch()
        _update_achievement_latest_controls(tab)

        fields_label = QLabel("Displayed Fields:")
        shared_styles.apply_shared_label_style(fields_label, "INFO_LABEL_STYLE")
        content_layout.addWidget(fields_label)
        fields = add_check_columns(content_layout, 3)
        for field_id, label_text in _ACHIEVEMENT_FIELD_OPTIONS:
            field_toggle = QCheckBox(label_text)
            field_toggle.setProperty("circleIndicator", True)
            field_toggle.setChecked(tab._default_bool(key, f"show_{field_id}"))
            field_toggle.stateChanged.connect(tab._save_settings)
            setattr(tab, f"achievement_pulse_show_{field_id}", field_toggle)
            fields.addWidget(field_toggle)

        _finalize_bucket_body(content_toggle, content_body)

    elif key == "abandonment_issues":
        selection_row = _aligned_row(content_layout, "Selection:")
        selection_mode = StyledComboBox()
        for label_text, mode in _ABANDONMENT_SELECTION_OPTIONS:
            selection_mode.addItem(label_text, mode)
        _set_combo_data(
            selection_mode,
            str(tab._widget_default(key, "selection_mode")),
        )
        selection_mode.currentIndexChanged.connect(tab._save_settings)
        selection_mode.currentIndexChanged.connect(
            lambda _index: _update_abandonment_controls(tab)
        )
        tab.abandonment_issues_selection_mode = selection_mode
        selection_row.addWidget(selection_mode)
        selection_row.addStretch()

        pinned_row = _aligned_row(content_layout, "Pinned Game:")
        pinned_game = StyledComboBox()
        pinned_game.setEditable(True)
        pinned_game.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        pinned_game.use_bounded_width(20)           # user data: a long title never widens the row
        pinned_game.addItem("Not set", None)
        pinned_game.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        pinned_game.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        pending_pinned = tab._widget_default(key, "pinned_appid")
        try:
            tab._abandonment_pending_pinned_appid = int(pending_pinned) if pending_pinned else None
        except (TypeError, ValueError):
            tab._abandonment_pending_pinned_appid = None
        _set_abandonment_pinned_appid(
            pinned_game,
            tab._abandonment_pending_pinned_appid,
        )
        pinned_game.currentIndexChanged.connect(tab._save_settings)
        tab.abandonment_issues_pinned_game = pinned_game
        pinned_row.addWidget(pinned_game)
        pinned_row.addStretch()

        playtime_row = _aligned_row(content_layout, "Ignore Sessions Under:")
        minimum_playtime = QSpinBox()
        minimum_playtime.setRange(0, 120)
        minimum_playtime.setSuffix(" min")
        minimum_playtime.setValue(tab._default_int(key, "minimum_playtime_minutes"))
        minimum_playtime.setToolTip(
            "Filter accidental launches while still allowing genuinely forgotten short starts."
        )
        minimum_playtime.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_minimum_playtime_minutes = minimum_playtime
        playtime_row.addWidget(minimum_playtime)
        playtime_row.addStretch()

        preferred_playtime_row = _aligned_row(content_layout, "Prefer Playtime Under:")
        preferred_playtime = QSpinBox()
        preferred_playtime.setRange(1, 1_000)
        preferred_playtime.setSuffix(" h")
        preferred_playtime.setValue(
            tab._default_int(key, "preferred_max_playtime_hours")
        )
        preferred_playtime.setToolTip(
            "Rank shorter starts first without forbidding games above this playtime."
        )
        preferred_playtime.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_preferred_max_playtime_hours = preferred_playtime
        preferred_playtime_row.addWidget(preferred_playtime)
        preferred_playtime_row.addStretch()

        preferred_unlocks_row = _aligned_row(content_layout, "Prefer Unlocks Up To:")
        preferred_unlocks = QSpinBox()
        preferred_unlocks.setRange(0, 100)
        preferred_unlocks.setValue(
            tab._default_int(key, "preferred_max_unlocked_achievements")
        )
        preferred_unlocks.setToolTip(
            "Use only existing local Achievement Pulse cache. Unknown counts stay neutral; this never requests achievements."
        )
        preferred_unlocks.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_preferred_max_unlocked_achievements = preferred_unlocks
        preferred_unlocks_row.addWidget(preferred_unlocks)
        preferred_unlocks_row.addStretch()

        least_half, preferred_half = add_pair_row(content_layout)
        inactivity_row = _aligned_row(least_half, "Minimum Inactivity:")
        minimum_inactivity = QSpinBox()
        minimum_inactivity.setRange(1, 1_000)
        minimum_inactivity.setSuffix(" wk")
        minimum_inactivity.setValue(tab._default_int(key, "minimum_inactivity_weeks"))
        minimum_inactivity.setToolTip(
            "Only source-verified last-played timestamps older than this threshold qualify."
        )
        minimum_inactivity.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_minimum_inactivity_weeks = minimum_inactivity
        inactivity_row.addWidget(minimum_inactivity)
        inactivity_row.addStretch()

        preferred_inactivity_row = _aligned_row(preferred_half, "Prefer Inactive For:")
        preferred_inactivity = QSpinBox()
        preferred_inactivity.setRange(1, 1_000)
        preferred_inactivity.setSuffix(" wk")
        preferred_inactivity.setValue(
            tab._default_int(key, "preferred_minimum_inactivity_weeks")
        )
        preferred_inactivity.setToolTip(
            "Rank games with verified last-played age beyond this point first. Steam purchase date is not available."
        )
        preferred_inactivity.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_preferred_minimum_inactivity_weeks = preferred_inactivity
        preferred_inactivity_row.addWidget(preferred_inactivity)
        preferred_inactivity_row.addStretch()

        never_row = _aligned_row(content_layout, "Never Show App IDs:")
        never_show = QLineEdit()
        never_show.setPlaceholderText("Example: 440, 570, 730")
        never_show.setMinimumWidth(260)
        never_show.setToolTip(
            "Valid text is a comma, semicolon, space, or line-separated list of positive Steam app IDs."
        )
        never_show.setText(
            format_appid_list(
                parse_appid_list(tab._widget_default(key, "never_show_appids"))
            )
        )
        never_show.editingFinished.connect(tab._save_settings)
        tab.abandonment_issues_never_show_appids = never_show
        never_row.addWidget(never_show)
        never_row.addStretch()

        refresh_row = QHBoxLayout()
        refresh_button = OutlinedButton("Refresh Steam Library", role="standard")
        refresh_button.setToolTip(
            "Explicitly refresh owned and recent games through the shared Steam request policy."
        )
        refresh_button.clicked.connect(lambda: _on_abandonment_manual_refresh(tab))
        refresh_status = QLabel("")
        shared_styles.mark_label_annotation(refresh_status)
        refresh_status.setStyleSheet(STATUS_LABEL_STYLE)
        refresh_status.setWordWrap(True)
        tab.abandonment_issues_refresh_btn = refresh_button
        tab.abandonment_issues_refresh_status = refresh_status
        refresh_row.addWidget(refresh_button)
        refresh_row.addWidget(refresh_status, 1)
        content_layout.addLayout(refresh_row)

        show_message = QCheckBox("Show Rediscovery Message")
        show_message.setProperty("circleIndicator", True)
        show_message.setToolTip(
            "Show the stable per-game rediscovery line beneath the game title."
        )
        show_message.setChecked(
            tab._default_bool(key, "show_rediscovery_message")
        )
        show_message.stateChanged.connect(tab._save_settings)
        tab.abandonment_issues_show_rediscovery_message = show_message
        content_layout.addWidget(show_message)

        fields_label = QLabel("Displayed Ledger Fields:")
        shared_styles.apply_shared_label_style(fields_label, "INFO_LABEL_STYLE")
        content_layout.addWidget(fields_label)
        fields = add_check_columns(content_layout, 3)
        for field_id, label_text, tooltip in _ABANDONMENT_FIELD_OPTIONS:
            field_toggle = QCheckBox(label_text)
            field_toggle.setProperty("circleIndicator", True)
            field_toggle.setToolTip(tooltip)
            field_toggle.setChecked(tab._default_bool(key, f"show_{field_id}"))
            field_toggle.stateChanged.connect(tab._save_settings)
            setattr(tab, f"abandonment_issues_show_{field_id}", field_toggle)
            fields.addWidget(field_toggle)

        artwork_row = _aligned_row(appearance_layout, "Artwork:")
        show_artwork = QCheckBox("Show Game Artwork")
        show_artwork.setProperty("circleIndicator", True)
        show_artwork.setChecked(tab._default_bool(key, "show_artwork"))
        show_artwork.stateChanged.connect(tab._save_settings)
        show_artwork.stateChanged.connect(lambda _state: _update_abandonment_controls(tab))
        tab.abandonment_issues_show_artwork = show_artwork
        artwork_row.addWidget(show_artwork)
        artwork_row.addStretch()

        shape_half, artwork_size_half = add_pair_row(appearance_layout)
        shape_row = _aligned_row(shape_half, "Artwork Shape:")
        artwork_shape = StyledComboBox()
        for shape_label, shape_value in _ABANDONMENT_ARTWORK_SHAPES:
            artwork_shape.addItem(shape_label, shape_value)
        _set_combo_data(
            artwork_shape,
            normalize_abandonment_artwork_shape(
                tab._widget_default(key, "artwork_shape")
            ),
        )
        artwork_shape.currentIndexChanged.connect(tab._save_settings)
        tab.abandonment_issues_artwork_shape = artwork_shape
        shape_row.addWidget(artwork_shape)
        shape_row.addStretch()

        artwork_size_row = _aligned_row(artwork_size_half, "Artwork Size:")
        artwork_size = QSpinBox()
        artwork_size.setRange(
            ABANDONMENT_ARTWORK_SIZE_MIN,
            ABANDONMENT_ARTWORK_SIZE_MAX,
        )
        artwork_size.setValue(
            tab._default_int(key, "artwork_size")
        )
        artwork_size.setSuffix(" px")
        artwork_size.setToolTip(
            "Portrait covers grow the authored card height as needed so artwork never clips."
        )
        artwork_size.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_artwork_size = artwork_size
        artwork_size_row.addWidget(artwork_size)
        artwork_size_row.addStretch()

        accent_row = _aligned_row(appearance_layout, "Backlog Accent:")
        tab._abandonment_accent_color = _coerce_rgba_color(
            tab._widget_default(key, "accent_color"),
            ABANDONMENT_ACCENT_RGBA,
        )
        accent_button = ColorSwatchButton(
            tab._abandonment_accent_color,
            title="Choose Abandonment Backlog Accent",
            show_alpha=True,
        )
        accent_button.color_changed.connect(
            lambda color: _set_abandonment_accent_color(tab, color)
        )
        tab.abandonment_issues_accent_color_btn = accent_button
        accent_row.addWidget(accent_button)
        accent_row.addStretch()

        guilt_half, most_half = add_pair_row(appearance_layout)
        guilt = QCheckBox("Guilt Desaturater (Older Artwork)")
        guilt.setProperty("circleIndicator", True)
        guilt.setChecked(tab._default_bool(key, "guilt_desaturater"))
        guilt.setToolTip(
            "Apply a smooth capped artwork-only desaturation curve from verified inactivity."
        )
        guilt.stateChanged.connect(tab._save_settings)
        guilt.stateChanged.connect(lambda _state: _update_abandonment_controls(tab))
        tab.abandonment_issues_guilt_desaturater = guilt
        guilt_half.addWidget(guilt)

        guilt_strength_row = _aligned_row(most_half, "Maximum Desaturation:")
        guilt_strength = QSpinBox()
        guilt_strength.setRange(0, 100)
        guilt_strength.setSuffix(" %")
        guilt_strength.setValue(tab._default_int(key, "guilt_desaturation_strength"))
        guilt_strength.valueChanged.connect(tab._save_settings)
        tab.abandonment_issues_guilt_desaturation_strength = guilt_strength
        guilt_strength_row.addWidget(guilt_strength)
        guilt_strength_row.addStretch()

        _update_abandonment_controls(tab)
        _finalize_bucket_body(content_toggle, content_body)

    _finalize_bucket_body(appearance_toggle, appearance_body)

    _finalize_bucket_body(toggle, body)
    if not visible:
        toggle.hide()
        body.hide()


def build_steam_ui(tab: "WidgetsTab", layout: QVBoxLayout) -> QWidget:
    """Build the lazy Steam Settings section."""
    steam_group = QGroupBox("Steam Widget")
    style_group_box(steam_group)
    root = fit_group_layout(QVBoxLayout(steam_group))

    tab.steam_enabled = QCheckBox("Enable Steam Widget")
    tab.steam_enabled.setProperty("circleIndicator", True)
    tab.steam_enabled.setToolTip(
        "Master switch for the Steam widget family. Turning it off disables every Steam card and hides all Steam settings."
    )
    tab.steam_enabled.setChecked(tab._default_bool("steam", "enabled"))
    tab.steam_enabled.stateChanged.connect(tab._save_settings)
    root.addWidget(tab.steam_enabled)

    tab._steam_controls_container = QWidget()
    _steam_controls_layout = QVBoxLayout(tab._steam_controls_container)
    _steam_controls_layout.setContentsMargins(0, 0, 0, 12)
    _steam_controls_layout.setSpacing(12)

    connection_toggle, connection_body, connection_layout = build_bucket_toggle(
        _steam_controls_layout,
        "Connection & Privacy",
        expanded=tab.get_widget_bucket_state("steam", "connection"),
        on_toggle=lambda checked: tab.set_widget_bucket_state("steam", "connection", checked),
        defer_initial_visibility=True,
    )

    info = QLabel(
        "Games You Follow uses your existing linked Steam identity to show public news "
        "from followed games. Opening Settings reads only encrypted-storage availability "
        "and bounded cached records; network refreshes run only while an enabled card is active."
    )
    info.setWordWrap(True)
    shared_styles.apply_shared_label_style(info, "INFO_LABEL_STYLE")
    connection_layout.addWidget(info)

    identity_row = _aligned_row(connection_layout, "Steam Identity:")
    tab.steam_connect_id_btn = OutlinedButton("Connect ID", role="standard")
    tab.steam_connect_id_btn.setToolTip(STEAM_CONNECT_ID_TIP)
    tab.steam_connect_id_btn.clicked.connect(lambda: _on_steam_connect_id(tab))
    tab.steam_identity_check = QLabel("Not connected")
    identity_row.addWidget(tab.steam_connect_id_btn)
    identity_row.addWidget(tab.steam_identity_check)
    identity_row.addStretch()

    key_row = _aligned_row(connection_layout, "Steam API Key:")
    tab.steam_connect_api_key_btn = OutlinedButton("Connect API KEY", role="standard")
    tab.steam_connect_api_key_btn.setToolTip(STEAM_CONNECT_API_KEY_TIP)
    tab.steam_connect_api_key_btn.clicked.connect(lambda: _on_steam_connect_api_key(tab))
    tab.steam_api_key_check = QLabel("Not connected")
    key_row.addWidget(tab.steam_connect_api_key_btn)
    key_row.addWidget(tab.steam_api_key_check)
    key_row.addStretch()

    connection_actions = QHBoxLayout()
    tab.steam_check_connection_btn = OutlinedButton("Check Saved Connection", role="standard")
    tab.steam_check_connection_btn.setToolTip("Check DPAPI storage state without decrypting credentials or contacting Steam.")
    tab.steam_check_connection_btn.clicked.connect(lambda: _on_steam_check_saved_connection(tab))
    tab.steam_disconnect_btn = OutlinedButton("Disconnect", role="standard")
    tab.steam_disconnect_btn.setToolTip(STEAM_DISCONNECT_TIP)
    tab.steam_disconnect_btn.clicked.connect(lambda: _on_steam_disconnect(tab))
    tab.steam_saved_connection_feedback = QLabel()
    tab.steam_saved_connection_feedback.setObjectName("steamSavedConnectionFeedback")
    tab.steam_saved_connection_feedback.hide()
    connection_actions.addWidget(tab.steam_check_connection_btn)
    connection_actions.addWidget(tab.steam_disconnect_btn)
    connection_actions.addWidget(tab.steam_saved_connection_feedback)
    connection_actions.addStretch()
    connection_layout.addLayout(connection_actions)

    privacy_row = _aligned_row(connection_layout, "Privacy Mode:")
    tab.steam_privacy_mode = StyledComboBox()
    tab.steam_privacy_mode.addItems(["Strict", "Balanced", "Rich"])
    tab.steam_privacy_mode.currentTextChanged.connect(tab._save_settings)
    tab._set_combo_text(tab.steam_privacy_mode, tab._default_str("steam", "privacy_mode"))
    privacy_row.addWidget(tab.steam_privacy_mode)
    privacy_row.addStretch()

    refresh_row = _aligned_row(connection_layout, "Steam Refresh Interval:")
    tab.steam_refresh_minutes = QSpinBox()
    tab.steam_refresh_minutes.setRange(5, 240)
    tab.steam_refresh_minutes.setSuffix(" min")
    tab.steam_refresh_minutes.setValue(tab._default_int("steam", "refresh_minutes"))
    tab.steam_refresh_minutes.setToolTip(
        "The shared freshness window for ordinary Steam data and the exact "
        "Abandonment Issues automatic game-change cadence. Long-lived sources keep "
        "their documented TTL; game rotation itself is cache-only."
    )
    tab.steam_refresh_minutes.valueChanged.connect(tab._save_settings)
    refresh_row.addWidget(tab.steam_refresh_minutes)
    refresh_row.addStretch()

    tab.steam_show_connection_info_icon = QCheckBox("Show Stale Connection Info Icon")
    tab.steam_show_connection_info_icon.setProperty("circleIndicator", True)
    tab.steam_show_connection_info_icon.setToolTip(
        "Show a small orange info icon when cached Steam data is at least one day stale and the connection needs attention."
    )
    tab.steam_show_connection_info_icon.setChecked(tab._default_bool("steam", "show_connection_info_icon"))
    tab.steam_show_connection_info_icon.stateChanged.connect(tab._save_settings)
    connection_layout.addWidget(tab.steam_show_connection_info_icon)

    tab.steam_access_status = QLabel()
    shared_styles.mark_label_annotation(tab.steam_access_status)
    connection_layout.addWidget(tab.steam_access_status)

    tab.steam_connection_status = QLabel()
    shared_styles.mark_label_annotation(tab.steam_connection_status)
    connection_layout.addWidget(tab.steam_connection_status)
    _hydrate_saved_connection_status(tab)

    _finalize_bucket_body(connection_toggle, connection_body)

    for key, label, fallback_position in _STEAM_CARD_ORDER:
        _build_card_group(
            tab, _steam_controls_layout, key, label, fallback_position,
        )
    _hydrate_achievement_selection_titles(tab)
    _hydrate_abandonment_library_choices(tab)

    root.addWidget(tab._steam_controls_container)
    tab.steam_enabled.stateChanged.connect(lambda _state: _update_steam_enabled_visibility(tab))
    _update_steam_enabled_visibility(tab)

    page = page_around(steam_group)
    layout.addWidget(page)
    return page


def load_steam_settings(tab: "WidgetsTab", widgets_config: Mapping[str, Any]) -> None:
    """Load saved non-secret Steam settings into the lazy section controls."""
    steam_config = _section_config(widgets_config, "steam")
    tab.steam_enabled.setChecked(
        bool(steam_config.get("enabled", tab._default_bool("steam", "enabled")))
    )
    tab._set_combo_text(
        tab.steam_privacy_mode,
        str(steam_config.get("privacy_mode", tab._default_str("steam", "privacy_mode"))),
    )
    try:
        tab.steam_refresh_minutes.setValue(
            int(steam_config.get("refresh_minutes", tab._default_int("steam", "refresh_minutes")))
        )
    except Exception:
        tab.steam_refresh_minutes.setValue(tab._default_int("steam", "refresh_minutes"))
    tab.steam_show_connection_info_icon.setChecked(
        bool(steam_config.get("show_connection_info_icon", tab._default_bool("steam", "show_connection_info_icon")))
    )

    for key, _label, fallback_position in _STEAM_CARD_ORDER:
        config = _section_config(widgets_config, key)
        getattr(tab, f"{key}_enabled").setChecked(
            bool(config.get("enabled", tab._default_bool(key, "enabled")))
        )
        tab._set_combo_text(
            getattr(tab, f"{key}_position"),
            str(config.get("position", tab._default_str(key, "position"))),
        )
        tab._set_combo_text(
            getattr(tab, f"{key}_monitor_combo"),
            str(config.get("monitor", tab._widget_default(key, "monitor"))),
        )
        getattr(tab, f"{key}_font_family").setCurrentFont(
            QFont(str(config.get("font_family", tab._default_str(key, "font_family"))))
        )
        try:
            getattr(tab, f"{key}_font_size").setValue(
                int(config.get("font_size", tab._default_int(key, "font_size")))
            )
        except Exception:
            getattr(tab, f"{key}_font_size").setValue(tab._default_int(key, "font_size"))
        if key == "steam_progress":
            for attr, lo, hi in (("story_cap", 1, 8),
                                 ("headline_truncation_chars", 48, 300)):
                value = config.get(attr, tab._default_int(key, attr))
                try:
                    parsed = max(lo, min(hi, int(value)))
                except (TypeError, ValueError):
                    parsed = tab._default_int(key, attr)
                getattr(tab, f"steam_progress_{attr}").setValue(parsed)
            tab.steam_progress_show_artwork.setChecked(
                bool(config.get("show_artwork", tab._default_bool(key, "show_artwork")))
            )
            tab.steam_progress_show_refresh_frame.setChecked(
                bool(config.get("show_refresh_frame", tab._default_bool(key, "show_refresh_frame")))
            )
            for attr in ("artwork_shape", "headline_alignment"):
                _set_combo_data(
                    getattr(tab, f"steam_progress_{attr}"),
                    str(config.get(attr, tab._default_str(key, attr))),
                    canonical_value=tab._default_str(key, attr),
                )
        if key == "friend_pulse":
            _set_combo_data(
                tab.friend_pulse_view_mode,
                str(config.get("view_mode", tab._default_str(key, "view_mode"))),
                canonical_value=tab._default_str(key, "view_mode"),
            )
            try:
                tab.friend_pulse_visible_row_capacity.setValue(
                    int(
                        config.get(
                            "visible_row_capacity",
                            tab._default_int(key, "visible_row_capacity"),
                        )
                    )
                )
            except Exception:
                tab.friend_pulse_visible_row_capacity.setValue(
                    tab._default_int(key, "visible_row_capacity")
                )
            tab.friend_pulse_show_names.setChecked(
                bool(config.get("show_names", tab._default_bool(key, "show_names")))
            )
            tab.friend_pulse_show_online_count.setChecked(
                bool(
                    config.get(
                        "show_online_count",
                        tab._default_bool(key, "show_online_count"),
                    )
                )
            )
            try:
                tab.friend_pulse_name_font_size.setValue(
                    int(
                        config.get(
                            "name_font_size",
                            tab._default_int(key, "name_font_size"),
                        )
                    )
                )
            except Exception:
                tab.friend_pulse_name_font_size.setValue(
                    tab._default_int(key, "name_font_size")
                )
        if key in {"achievement_pulse", "abandonment_issues"}:
            header_fill_fallback = (11, 16, 22, 230)
            header_text_fallback = (255, 255, 255, 230)
            header_border_fallback = (229, 237, 244, 216)
            header_fill = _coerce_rgba_color(
                config.get(
                    "header_fill_color",
                    tab._widget_default(key, "header_fill_color"),
                ),
                header_fill_fallback,
            )
            header_text = _coerce_rgba_color(
                config.get(
                    "header_text_color",
                    tab._widget_default(key, "header_text_color"),
                ),
                header_text_fallback,
            )
            header_border = _coerce_rgba_color(
                config.get(
                    "header_border_color",
                    tab._widget_default(key, "header_border_color"),
                ),
                header_border_fallback,
            )
            setattr(tab, f"_{key}_header_fill_color", header_fill)
            setattr(tab, f"_{key}_header_text_color", header_text)
            setattr(tab, f"_{key}_header_border_color", header_border)
        if key == "achievement_pulse":
            _set_achievement_selection_mode(
                tab.achievement_pulse_selection_mode,
                str(config.get("selection_mode", tab._widget_default(key, "selection_mode"))),
                canonical_mode=str(tab._widget_default(key, "selection_mode")),
            )
            try:
                tab.achievement_pulse_custom_appid.setValue(
                    int(config.get("custom_appid", tab._widget_default(key, "custom_appid")) or 0)
                )
            except Exception:
                tab.achievement_pulse_custom_appid.setValue(0)
            tab.achievement_pulse_show_artwork.setChecked(
                bool(config.get("show_artwork", tab._default_bool(key, "show_artwork")))
            )
            _set_combo_data(
                tab.achievement_pulse_artwork_shape,
                str(config.get("artwork_shape", tab._default_str(key, "artwork_shape"))),
                canonical_value=tab._default_str(key, "artwork_shape"),
            )
            try:
                tab.achievement_pulse_square_artwork_size.setValue(
                    int(
                        config.get(
                            "square_artwork_size",
                            tab._default_int(
                                key,
                                "square_artwork_size"),
                        )
                    )
                )
            except (TypeError, ValueError):
                tab.achievement_pulse_square_artwork_size.setValue(
                    tab._default_int(key, "square_artwork_size")
                )
            tab._achievement_capsule_fill_color = _coerce_rgba_color(
                config.get(
                    "capsule_fill_color",
                    tab._widget_default(key, "capsule_fill_color"),
                ),
                ACHIEVEMENT_CAPSULE_FILL_RGBA,
            )
            tab.achievement_pulse_capsule_fill_color_btn.set_color(
                tab._achievement_capsule_fill_color
            )
            tab._achievement_capsule_border_color = _coerce_rgba_color(
                config.get(
                    "capsule_border_color",
                    tab._widget_default(key, "capsule_border_color"),
                ),
                ACHIEVEMENT_CAPSULE_BORDER_RGBA,
            )
            tab.achievement_pulse_capsule_border_color_btn.set_color(
                tab._achievement_capsule_border_color
            )
            double_capsules = config.get(
                "double_capsules",
                config.get(
                    "double_capsule_long_data",
                    tab._default_bool(key, "double_capsules"),
                ),
            )
            tab.achievement_pulse_double_capsules.setChecked(bool(double_capsules))
            tab.achievement_pulse_progress_pulse.setChecked(
                bool(config.get("progress_pulse", tab._default_bool(key, "progress_pulse")))
            )
            tab.achievement_pulse_progress_circle_material.setChecked(
                bool(config.get("progress_circle_material", tab._default_bool(key, "progress_circle_material")))
            )
            for _label, attr_name, payload_key, _tip in _ACHIEVEMENT_PULSE_SURFACE_ROWS:
                _set_combo_data(
                    getattr(tab, attr_name),
                    str(config.get(payload_key, tab._widget_default(key, payload_key))),
                )
            tab.achievement_pulse_shelf_style.setChecked(
                bool(config.get("shelf_style", tab._default_bool(key, "shelf_style")))
            )
            try:
                tab.achievement_pulse_capsule_font_size.setValue(
                    int(
                        config.get(
                            "capsule_font_size",
                            tab._default_int(
                                key,
                                "capsule_font_size"),
                        )
                    )
                )
            except (TypeError, ValueError):
                tab.achievement_pulse_capsule_font_size.setValue(
                    tab._default_int(key, "capsule_font_size")
                )
            tab.achievement_pulse_show_latest.setChecked(
                bool(config.get("show_latest", tab._default_bool(key, "show_latest")))
            )
            tab.achievement_pulse_show_latest_artwork.setChecked(
                bool(
                    config.get(
                        "show_latest_achievement_artwork",
                        tab._default_bool(key, "show_latest_achievement_artwork"),
                    )
                )
            )
            try:
                tab.achievement_pulse_latest_unlock_count.setValue(
                    int(config.get("latest_unlock_count", tab._default_int(key, "latest_unlock_count")))
                )
            except Exception:
                tab.achievement_pulse_latest_unlock_count.setValue(
                    tab._default_int(key, "latest_unlock_count")
                )
            for field_id, _label_text in _ACHIEVEMENT_FIELD_OPTIONS:
                getattr(tab, f"achievement_pulse_show_{field_id}").setChecked(
                    bool(
                        config.get(
                            f"show_{field_id}",
                            tab._default_bool(key, f"show_{field_id}"),
                        )
                    )
                )
            _update_achievement_artwork_controls(tab)
            _update_achievement_latest_controls(tab)
            _update_achievement_capsule_style_controls(tab)
        elif key == "abandonment_issues":
            _set_combo_data(
                tab.abandonment_issues_selection_mode,
                str(config.get("selection_mode", tab._default_str(key, "selection_mode"))),
                canonical_value=tab._default_str(key, "selection_mode"),
            )
            pinned_value = config.get("pinned_appid", tab._widget_default(key, "pinned_appid"))
            try:
                tab._abandonment_pending_pinned_appid = int(pinned_value) if pinned_value else None
            except (TypeError, ValueError):
                tab._abandonment_pending_pinned_appid = None
            _set_abandonment_pinned_appid(
                tab.abandonment_issues_pinned_game,
                tab._abandonment_pending_pinned_appid,
            )
            for setting_key, attr_name in (
                ("minimum_playtime_minutes", "abandonment_issues_minimum_playtime_minutes"),
                (
                    "preferred_max_playtime_hours",
                    "abandonment_issues_preferred_max_playtime_hours",
                ),
                (
                    "preferred_max_unlocked_achievements",
                    "abandonment_issues_preferred_max_unlocked_achievements",
                ),
                ("minimum_inactivity_weeks", "abandonment_issues_minimum_inactivity_weeks"),
                (
                    "preferred_minimum_inactivity_weeks",
                    "abandonment_issues_preferred_minimum_inactivity_weeks",
                ),
                ("artwork_size", "abandonment_issues_artwork_size"),
                ("guilt_desaturation_strength", "abandonment_issues_guilt_desaturation_strength"),
            ):
                try:
                    getattr(tab, attr_name).setValue(
                        int(config.get(setting_key, tab._default_int(key, setting_key)))
                    )
                except (TypeError, ValueError):
                    getattr(tab, attr_name).setValue(
                        tab._default_int(key, setting_key)
                    )
            tab.abandonment_issues_never_show_appids.setText(
                format_appid_list(
                    parse_appid_list(
                        config.get(
                            "never_show_appids",
                            tab._widget_default(key, "never_show_appids"),
                        )
                    )
                )
            )
            tab.abandonment_issues_show_artwork.setChecked(
                bool(config.get("show_artwork", tab._default_bool(key, "show_artwork")))
            )
            _set_combo_data(
                tab.abandonment_issues_artwork_shape,
                normalize_abandonment_artwork_shape(
                    config.get(
                        "artwork_shape",
                        tab._default_str(key, "artwork_shape"),
                    )
                ),
                canonical_value=normalize_abandonment_artwork_shape(
                    tab._default_str(key, "artwork_shape")
                ),
            )
            tab._abandonment_accent_color = _coerce_rgba_color(
                config.get(
                    "accent_color",
                    tab._widget_default(key, "accent_color"),
                ),
                ABANDONMENT_ACCENT_RGBA,
            )
            tab.abandonment_issues_accent_color_btn.set_color(
                tab._abandonment_accent_color
            )
            tab.abandonment_issues_guilt_desaturater.setChecked(
                bool(config.get("guilt_desaturater", tab._default_bool(key, "guilt_desaturater")))
            )
            tab.abandonment_issues_show_rediscovery_message.setChecked(
                bool(
                    config.get(
                        "show_rediscovery_message",
                        tab._default_bool(key, "show_rediscovery_message"),
                    )
                )
            )
            for field_id, _label_text, _tooltip in _ABANDONMENT_FIELD_OPTIONS:
                getattr(tab, f"abandonment_issues_show_{field_id}").setChecked(
                    bool(
                        config.get(
                            f"show_{field_id}",
                            tab._default_bool(key, f"show_{field_id}"),
                        )
                    )
                )
            tab.abandonment_issues_refresh_status.clear()
            _update_abandonment_controls(tab)

    _update_steam_enabled_visibility(tab)
    _hydrate_saved_connection_status(tab)
    _hydrate_abandonment_library_choices(tab)


def _save_card(tab: "WidgetsTab", key: str) -> dict[str, Any]:
    payload = tab._widget_save_base(key)
    payload.update({
        "enabled": getattr(tab, f"{key}_enabled").isChecked(),
        "position": getattr(tab, f"{key}_position").currentText(),
        "monitor": tab._monitor_value_from_combo(
            key, getattr(tab, f"{key}_monitor_combo")
        ),
        "font_family": getattr(tab, f"{key}_font_family").currentFont().family(),
        "font_size": int(getattr(tab, f"{key}_font_size").value()),
    })
    if key == "steam_progress":
        payload.update({
            "story_cap": int(tab.steam_progress_story_cap.value()),
            "headline_truncation_chars": int(tab.steam_progress_headline_truncation_chars.value()),
            "headline_alignment": str(tab.steam_progress_headline_alignment.currentData()),
            "show_artwork": bool(tab.steam_progress_show_artwork.isChecked()),
            "show_refresh_frame": bool(tab.steam_progress_show_refresh_frame.isChecked()),
            "artwork_shape": str(tab.steam_progress_artwork_shape.currentData()),
        })
    if key in {"achievement_pulse", "abandonment_issues"}:
        payload["header_fill_color"] = _rgba_payload(
            getattr(tab, f"_{key}_header_fill_color")
        )
        payload["header_text_color"] = _rgba_payload(
            getattr(tab, f"_{key}_header_text_color")
        )
        payload["header_border_color"] = _rgba_payload(
            getattr(tab, f"_{key}_header_border_color")
        )
    if key == "achievement_pulse":
        payload["selection_mode"] = str(tab._combo_data_or_widget_default("achievement_pulse", "selection_mode", tab.achievement_pulse_selection_mode))
        custom_appid = int(tab.achievement_pulse_custom_appid.value())
        payload["custom_appid"] = custom_appid or None
        payload["show_artwork"] = bool(tab.achievement_pulse_show_artwork.isChecked())
        payload["artwork_shape"] = str(
            tab._combo_data_or_widget_default(
                "achievement_pulse", "artwork_shape", tab.achievement_pulse_artwork_shape
            )
        )
        payload["square_artwork_size"] = int(tab.achievement_pulse_square_artwork_size.value())
        payload.pop("double_capsule_long_data", None)
        payload["double_capsules"] = bool(tab.achievement_pulse_double_capsules.isChecked())
        payload["progress_pulse"] = bool(tab.achievement_pulse_progress_pulse.isChecked())
        payload["progress_circle_material"] = bool(
            tab.achievement_pulse_progress_circle_material.isChecked()
        )
        for _label, attr_name, payload_key, _tip in _ACHIEVEMENT_PULSE_SURFACE_ROWS:
            payload[payload_key] = normalize_pulse_child_surface_mode(
                getattr(tab, attr_name).currentData()
            )
        payload["shelf_style"] = bool(tab.achievement_pulse_shelf_style.isChecked())
        payload["capsule_font_size"] = int(tab.achievement_pulse_capsule_font_size.value())
        payload["capsule_fill_color"] = _rgba_payload(tab._achievement_capsule_fill_color)
        payload["capsule_border_color"] = _rgba_payload(tab._achievement_capsule_border_color)
        payload["show_latest"] = bool(tab.achievement_pulse_show_latest.isChecked())
        payload["show_latest_achievement_artwork"] = bool(
            tab.achievement_pulse_show_latest_artwork.isChecked()
        )
        payload["latest_unlock_count"] = int(tab.achievement_pulse_latest_unlock_count.value())
        for field_id, _label_text in _ACHIEVEMENT_FIELD_OPTIONS:
            payload[f"show_{field_id}"] = bool(getattr(tab, f"achievement_pulse_show_{field_id}").isChecked())
    elif key == "abandonment_issues":
        payload["selection_mode"] = str(
            tab._combo_data_or_widget_default(
                "abandonment_issues", "selection_mode", tab.abandonment_issues_selection_mode
            )
        )
        pinned_data = tab.abandonment_issues_pinned_game.currentData()
        payload["pinned_appid"] = int(pinned_data) if pinned_data else None
        payload.pop("minimum_playtime_hours", None)
        payload["minimum_playtime_minutes"] = int(
            tab.abandonment_issues_minimum_playtime_minutes.value()
        )
        payload["preferred_max_playtime_hours"] = int(
            tab.abandonment_issues_preferred_max_playtime_hours.value()
        )
        payload["preferred_max_unlocked_achievements"] = int(
            tab.abandonment_issues_preferred_max_unlocked_achievements.value()
        )
        payload["minimum_inactivity_weeks"] = int(
            tab.abandonment_issues_minimum_inactivity_weeks.value()
        )
        payload["preferred_minimum_inactivity_weeks"] = int(
            tab.abandonment_issues_preferred_minimum_inactivity_weeks.value()
        )
        payload.pop("rotation_interval_minutes", None)
        normalized_never_show = parse_appid_list(
            tab.abandonment_issues_never_show_appids.text()
        )
        payload["never_show_appids"] = list(normalized_never_show)
        tab.abandonment_issues_never_show_appids.setText(
            format_appid_list(normalized_never_show)
        )
        payload["show_artwork"] = bool(
            tab.abandonment_issues_show_artwork.isChecked()
        )
        payload["artwork_shape"] = str(
            tab._combo_data_or_widget_default(
                "abandonment_issues", "artwork_shape", tab.abandonment_issues_artwork_shape
            )
        )
        payload["artwork_size"] = int(tab.abandonment_issues_artwork_size.value())
        payload["accent_color"] = _rgba_payload(tab._abandonment_accent_color)
        payload["guilt_desaturater"] = bool(
            tab.abandonment_issues_guilt_desaturater.isChecked()
        )
        payload["guilt_desaturation_strength"] = int(
            tab.abandonment_issues_guilt_desaturation_strength.value()
        )
        payload["show_rediscovery_message"] = bool(
            tab.abandonment_issues_show_rediscovery_message.isChecked()
        )
        for field_id, _label_text, _tooltip in _ABANDONMENT_FIELD_OPTIONS:
            payload[f"show_{field_id}"] = bool(
                getattr(tab, f"abandonment_issues_show_{field_id}").isChecked()
            )
    elif key == "friend_pulse":
        payload["view_mode"] = str(
            tab._combo_data_or_widget_default(
                "friend_pulse",
                "view_mode",
                tab.friend_pulse_view_mode,
            )
        )
        payload["visible_row_capacity"] = int(
            tab.friend_pulse_visible_row_capacity.value()
        )
        payload["show_names"] = bool(tab.friend_pulse_show_names.isChecked())
        payload["show_online_count"] = bool(
            tab.friend_pulse_show_online_count.isChecked()
        )
        payload["name_font_size"] = int(tab.friend_pulse_name_font_size.value())
    return payload


def save_steam_settings(tab: "WidgetsTab") -> tuple[dict[str, Any], ...]:
    """Return shared Steam settings plus all four card payloads."""
    steam_payload = {
        "enabled": bool(tab.steam_enabled.isChecked()),
        "privacy_mode": tab.steam_privacy_mode.currentText(),
        "refresh_minutes": int(tab.steam_refresh_minutes.value()),
        "show_connection_info_icon": bool(tab.steam_show_connection_info_icon.isChecked()),
    }
    return (
        steam_payload,
        _save_card(tab, "steam_progress"),
        _save_card(tab, "achievement_pulse"),
        _save_card(tab, "abandonment_issues"),
        _save_card(tab, "friend_pulse"),
    )
