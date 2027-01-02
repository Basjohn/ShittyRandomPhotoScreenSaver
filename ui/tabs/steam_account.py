"""Steam's account in Settings and in Guided Setup: the linked Steam ID, the Web API key, and what is said of them.

None of it is a setting: ``SteamConnectionController`` tests, stores and removes it; the network and the files are the
workers'. What is under way belongs to ``SteamAccount``, which lives as long as the Widgets tab (or the Setup page) and
not as long as Steam's page: that goes when Steam is switched off on Setup, and one made afterwards shows how it ended.
The key stands in the dialog it is pasted into and nowhere else, no log and no setting."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import threading
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget
from shiboken6 import Shiboken

from core.account_setup.controllers import SteamConnectionController, SteamConnectionStatus
from core.logging.logger import get_logger
from core.steam.credentials import get_storage_status, normalize_api_key
from core.threading.manager import ThreadManager
from core.windows.secure_url_launcher import (
    LINK_OPENS_AFTER_SAVER, SIGN_IN_NEEDS_USER_DESKTOP, on_secure_desktop, open_url,
)
from ui.settings_outside_effects import with_outside_effect_note
from ui.settings_theme_runtime import get_active_settings_theme
from ui.styled_popup import StyledPopup, popup_body
from ui.tabs.shared_styles import add_aligned_row, bind_shared_styles, mark_label_annotation, show_status
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from core.settings.storage_paths import ProfileRef
    from core.steam.openid import SteamOpenIdLinkSession
    from ui.tabs.widget_page import WidgetPage

logger = get_logger(__name__)

API_KEY_URL = "https://steamcommunity.com/dev/apikey"
CONNECT_ID_TIP = with_outside_effect_note("Link SteamID64 through Steam's official OpenID page.")
CONNECT_KEY_TIP = with_outside_effect_note("Open Steam's key page or explicitly paste a key to Save & Test.")
SAVE_TEST_TIP = with_outside_effect_note("Test the key with Steam, then store it encrypted for this user.")
CHECK_TIP = "Check DPAPI storage state without decrypting credentials or contacting Steam."
DISCONNECT_TIP = with_outside_effect_note("Remove the saved Steam key, identity and account-private cache.")
DISCONNECT_MESSAGE = with_outside_effect_note(
    "Remove the encrypted Steam key, linked identity, and account-private Steam cache for this user?",
    separator="\n\n",
)
_LOOKS = {"connected": "success", "warning": "warning", "error": "error"}


class Shown:
    """What more than one page can show, one after another: each hears of a change while its widget lives."""

    def __init__(self) -> None:
        self._pages: list[tuple[QWidget, Callable[[], None]]] = []

    def show_on(self, widget: QWidget, show: Callable[[], None]) -> None:
        """Show it now, and again at each change until ``widget`` dies."""
        self._pages.append((widget, show))
        show()

    def tell(self) -> None:
        self._pages = [page for page in self._pages if Shiboken.isValid(page[0])]
        for _widget, show in tuple(self._pages):
            show()


class SteamAccount(Shown):
    """``owner``: a popup's parent, and what is under way ends with it. ``profile``: where the account is kept.

    A popup waits for its answer, and the page or even the owner can die meanwhile: nothing here touches a widget but
    through ``tell``."""

    def __init__(self, owner: QWidget, profile: "ProfileRef") -> None:
        super().__init__()
        self._owner, self.profile = owner, profile
        self._over = threading.Event()
        self._session: SteamOpenIdLinkSession | None = None     # a sign-in the browser has not answered yet
        self._linked: str | None = None                         # an ID that was confirmed and has no key yet
        #: A key is being tested or the account removed: nothing else can begin.
        self.busy = False
        #: Called when another account, or none, is the saved one.
        self.changed = Shown()
        self.said = self._saved_status()
        owner.destroyed.connect(lambda *_: self.end())

    def end(self) -> None:
        """No page is left to show it: a sign-in stops waiting and a key still being tested is not stored."""
        self._over.set()
        self._stop_waiting()

    def _controller(self) -> SteamConnectionController:
        return SteamConnectionController(profile=self.profile,
                                         storage_status_reader=lambda: get_storage_status(profile=self.profile))

    def _saved_status(self, explicit: bool = False) -> SteamConnectionStatus:
        """What is stored, by its files alone: nothing is decrypted and Steam is not asked."""
        return self._controller().inspect_saved_connection(self._linked, explicit=explicit)

    def _say(self, status: SteamConnectionStatus) -> None:
        self.said = status
        self.tell()

    def _say_words(self, words: str, state: str = "pending") -> None:
        """How it goes, or why it does not. Whether an account is saved stays as it was."""
        self._say(replace(self.said, message=words, state=state, feedback=None))

    def _say_failed(self, words: str) -> None:
        saved = self._saved_status()
        if saved.identity_ready and saved.key_ready and "saved connection" not in words:
            words = f"{words} Your saved connection remains."
        self._say(replace(saved, message=words, state="error"))

    def _submit(self, work: Callable[[], Any], name: str, finished: Callable[[Any], None]) -> None:
        """``finished`` hears the result, None where the work broke off, unless the owner went meanwhile."""
        def tell(task: Any) -> None:
            if not self._over.is_set():
                finished(task.result if task.success else None)

        ThreadManager.require_app_shared().submit_io_task(
            work, task_id=name, callback=lambda task: ThreadManager.run_on_ui_thread(lambda: tell(task)))

    def check(self) -> None:
        """Say what is stored; the click is answered beside the button."""
        if not self.busy:
            self._say(self._saved_status(explicit=True))

    def look_again(self) -> None:
        """The page was filled anew: Guided Setup may have connected or removed the account since."""
        saved = self._saved_status()
        if (saved.identity_ready, saved.key_ready) != (self.said.identity_ready, self.said.key_ready):
            self._say(saved)

    # ---- the ID ----------------------------------------------------------------------------------------------------

    def _stop_waiting(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            session.close()

    def connect_id(self) -> None:
        """Sign in with Steam in the browser. One begun before and not answered there is given up for the new one."""
        if on_secure_desktop():
            self._say_words(SIGN_IN_NEEDS_USER_DESKTOP, "error")
            return
        popup = StyledPopup(
            self._owner,
            "Connect Steam ID",
            "SRPSS opens Steam's official sign-in page. Your password never enters SRPSS. "
            "A Steam Guard check is normal, then Steam returns to a temporary local SRPSS callback. "
            "If Steam asks for a website or domain, use <b>localhost</b>.",
            icon_type="info",
            buttons=[("Open Steam", "open"), ("Cancel", "cancel")],
        )
        popup.exec()
        if popup.result_value != "open" or self._over.is_set():
            return
        self._stop_waiting()
        try:
            self._session, address = self._controller().begin_identity_link()
            session = self._session
            self._say_words("Waiting for Steam identity confirmation in your browser.")
            if not open_url(address, prefer_direct=True, source="steam_settings"):
                self._stop_waiting()
                self._say_failed("Could not open the Steam identity page.")
                return

            def finished(result: Any) -> None:
                if self._session is not session:                # another one was begun, or a key saved, meanwhile
                    return
                self._session = None
                if result is None or not result.success:
                    self._say_failed(getattr(result, "message", "Steam identity connection failed. Please try again."))
                    return
                saved, self._linked = self._saved_status(), result.steam_id64
                words = result.message + (" Until then your saved connection stays in use." if saved.key_ready else "")
                self._say(SteamConnectionStatus(words, "pending", True, saved.key_ready))

            self._submit(session.wait_for_result, "steam_openid_link", finished)
        except Exception as exc:
            logger.warning("[STEAM_TAB] A sign-in could not start (%s)", type(exc).__name__)
            self._stop_waiting()
            self._say_failed("Could not start Steam identity linking. Please try again.")

    # ---- the key ---------------------------------------------------------------------------------------------------

    def connect_key(self) -> None:
        popup = StyledPopup(
            self._owner,
            "Connect Steam API Key",
            "Steam opens its official Web API key page. A Steam Guard check is normal. "
            "If Steam asks for a website or domain, use <b>localhost</b>.",
            icon_type="info",
            buttons=[("Open Key Page", "open"), ("Paste Key", "paste"), ("Cancel", "cancel")],
        )
        popup.exec()
        if popup.result_value not in ("open", "paste") or self._over.is_set():
            return
        if popup.result_value == "open":
            if not open_url(API_KEY_URL, prefer_direct=True, source="steam_settings"):
                self._say_words("Could not open Steam's API key page.", "error")
                return
            if on_secure_desktop():
                self._say_words(LINK_OPENS_AFTER_SAVER)
        KeyDialog(self._owner, self).exec()

    def save_key(self, key: str) -> bool:
        """Test ``key`` with the linked ID and store both; whether that began."""
        controller, linked = self._controller(), self._linked
        key, validation = controller.validate_input(key, linked)
        if not validation.can_test:
            self._say_words(validation.message, "warning")
            return False
        self._stop_waiting()

        def finished(status: SteamConnectionStatus | None) -> None:
            self.busy = False
            if status is None or not status.key_ready:
                self._say_failed(status.message if status else
                                 "Steam credential test failed. Your saved connection was left unchanged.")
                return
            self._say(status)
            self.changed.tell()

        return self._begin(
            "Testing Steam API key before encrypted storage.",
            lambda: controller.test_and_save_credentials(key, linked, is_current=lambda: not self._over.is_set()),
            "steam_credential_test", finished, "Could not start the Steam credential test.")

    # ---- none ------------------------------------------------------------------------------------------------------

    def disconnect(self) -> None:
        """Remove it, once the user said so: also when the page they said it on is gone by then."""
        if not StyledPopup.question(self._owner, "Disconnect Steam", DISCONNECT_MESSAGE, yes_text="Disconnect",
                                    no_text="Cancel", default_to_yes=False):
            return
        self._stop_waiting()

        def finished(status: SteamConnectionStatus | None) -> None:
            self.busy = False
            if status is None:
                self._say(replace(self._saved_status(), state="error",
                                  message="Steam disconnect did not complete. Please try again."))
                return
            self._linked = None
            self._say(status)
            self.changed.tell()

        self._begin("Disconnecting Steam and clearing account-private cache.", self._controller().disconnect,
                    "steam_disconnect", finished, "Could not start Steam disconnect.")

    def _begin(self, words: str, work: Callable[[], Any], name: str, finished: Callable[[Any], None], refused: str) -> bool:
        self.busy = True
        self._say_words(words)
        try:
            self._submit(work, name, finished)
        except Exception as exc:
            logger.warning("[STEAM_TAB] %s could not start (%s)", name, type(exc).__name__)
            self.busy = False
            self._say_words(refused, "error")
            return False
        return True


class KeyDialog(QDialog):
    """Where the key is pasted, in plain sight: it is pasted once and looked over. Never filled from what is saved.
    A key that cannot be tested stays there with the reason under it."""

    def __init__(self, parent: QWidget, account: SteamAccount) -> None:
        super().__init__(parent)
        self._drag_offset = None
        self._account = account
        self.setObjectName("steamApiKeyDialog")
        self.setWindowTitle("Paste Steam API Key")
        self.setModal(True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)              # and the key with it
        self.setMinimumWidth(430)
        theme = get_active_settings_theme()

        def rgba(token: str) -> str:
            value = theme.color(token)
            return f"rgba({value.r}, {value.g}, {value.b}, {value.a})"

        self.setStyleSheet(f"#popupContainer QLabel {{ color: {rgba('popup.message.text')}; }}")
        rows = QVBoxLayout(popup_body(self, theme))
        rows.setContentsMargins(22, 22, 22, 20)
        rows.setSpacing(12)
        heading = QLabel("Steam Web API Key")
        heading.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {rgba('popup.title.text')};")
        rows.addWidget(heading)
        message = QLabel("Paste the key from Steam's official page. A Steam Guard check is normal. "
                         "If Steam asks for a website or domain, use <b>localhost</b>.")
        message.setTextFormat(Qt.TextFormat.RichText)
        bind_shared_styles(message, "INFO_LABEL_STYLE", base_style="", trailing_style=" font-size: 13px;")
        message.setWordWrap(True)
        rows.addWidget(message)
        self.key = QLineEdit()
        self.key.setObjectName("steamApiKeyInput")
        bind_shared_styles(self.key, "SPINBOX_STYLE")       # Settings' own opaque border: no translucent seams
        self.key.setPlaceholderText("Steam Web API key")
        self.key.setMinimumWidth(340)
        rows.addWidget(self.key)
        self.refusal = QLabel()
        self.refusal.setWordWrap(True)
        self.refusal.hide()
        rows.addWidget(self.refusal)
        line = QHBoxLayout()
        for words, pressed in (("Paste Key", self._paste), ("Save && Test", self._save_it), ("Cancel", self.reject)):
            button = OutlinedButton(words, role="secondary")
            button.setMinimumHeight(32)
            button.clicked.connect(lambda _checked=False, pressed=pressed: pressed())
            line.addWidget(button)
            if pressed == self._paste:
                line.addStretch()
            elif pressed == self._save_it:
                button.setToolTip(SAVE_TEST_TIP)
        rows.addLayout(line)

    def _paste(self) -> None:
        self.key.setText(normalize_api_key(QApplication.clipboard().text()))

    def _save_it(self) -> None:
        self.key.setText(normalize_api_key(self.key.text()))
        if self._account.save_key(self.key.text()):
            self.accept()
            return
        self.refusal.setText(self._account.said.message)
        show_status(self.refusal, "warning")
        self.refusal.show()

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


# ---- what a page shows of it ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Connection:
    """The buttons and the words behind them, as the page that made them laid them out."""

    connect_id: QWidget
    identity: QLabel
    connect_key: QWidget
    key: QLabel
    disconnect: QWidget
    feedback: QLabel


def show_connection(account: SteamAccount, on: Connection) -> None:
    """Keep the words behind the buttons true, and the buttons free only for what can begin now."""
    def show() -> None:
        said = account.said
        for label, ready in ((on.identity, said.identity_ready), (on.key, said.key_ready)):
            label.setText("Saved (unchecked)" if not said.storage_checked else "Connected" if ready else "Not connected")
            show_status(label, "success" if ready and said.storage_checked else "warning")
        for button in (on.connect_id, on.connect_key, on.disconnect):
            button.setEnabled(not account.busy)
        on.feedback.setText(said.feedback or "")
        show_status(on.feedback, "success" if said.feedback_success else "warning")
        on.feedback.setVisible(bool(said.feedback))
    account.show_on(on.identity, show)


def show_status_lines(account: SteamAccount, access: QLabel, status: QLabel) -> None:
    """Whether the cards can read the account, and what was last said of it."""
    def show() -> None:
        said = account.said
        ready = said.identity_ready and said.key_ready
        if ready and not said.storage_checked:
            access.setText("Saved credentials; keyring availability is unchecked.")
        else:
            access.setText("Steam Account Access Is Ready." if ready else "Please Connect Both For Access")
        show_status(access, "success" if ready and said.storage_checked else "warning")
        status.setText(said.message)
        show_status(status, _LOOKS.get(said.state, "pending"))
    account.show_on(status, show)


def account_of(tab: QWidget) -> SteamAccount:
    """The Widgets tab's one, made when Steam's page is first opened."""
    account = getattr(tab, "_steam_account", None)
    if account is None:
        account = tab._steam_account = SteamAccount(tab, tab._settings.get_storage_root())
    return account


def _button(words: str, tooltip: str, pressed: Callable[[], None]) -> OutlinedButton:
    button = OutlinedButton(words, role="standard")
    button.setToolTip(tooltip)
    button.clicked.connect(lambda: pressed())
    return button


def add_account(page: "WidgetPage", rows: QVBoxLayout, _control: None) -> Callable[[], None]:
    """The ID, the key, and the two buttons for both."""
    account = account_of(page._tab)
    connect_id = _button("Connect ID", CONNECT_ID_TIP, account.connect_id)
    connect_key = _button("Connect API KEY", CONNECT_KEY_TIP, account.connect_key)
    disconnect = _button("Disconnect", DISCONNECT_TIP, account.disconnect)
    identity, key, feedback = QLabel(), QLabel(), QLabel()
    for label, button, check in (("Steam Identity:", connect_id, identity), ("Steam API Key:", connect_key, key)):
        line, _label = add_aligned_row(rows, label, wrap=False)
        line.addWidget(button)
        line.addWidget(check)
        line.addStretch()
    line = QHBoxLayout()
    for widget in (_button("Check Saved Connection", CHECK_TIP, account.check), disconnect, feedback):
        line.addWidget(widget)
    line.addStretch()
    rows.addLayout(line)
    show_connection(account, Connection(connect_id, identity, connect_key, key, disconnect, feedback))
    return account.look_again


def add_status(page: "WidgetPage", rows: QVBoxLayout, _control: None) -> Callable[[], None]:
    access, status = QLabel(), QLabel()
    for label in (access, status):
        mark_label_annotation(label)
        rows.addWidget(label)
    show_status_lines(account_of(page._tab), access, status)
    return lambda: None                     # ``add_account``'s asks for both


__all__ = ["Connection", "DISCONNECT_MESSAGE", "KeyDialog", "SAVE_TEST_TIP", "Shown", "SteamAccount", "account_of", "add_account",
           "add_status", "show_connection", "show_status_lines"]
