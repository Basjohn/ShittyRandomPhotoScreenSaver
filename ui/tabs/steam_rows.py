"""The Steam page's own rows (``Own`` in ``core/settings/section_spec.py``): the games by name, the ones never to show, and
the button that asks Steam for the library now.

The names come from what the cards have cached, read by a worker; only the button goes to the network. Both outlive the page
as the account does (``ui/tabs/steam_account.py``)."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from core.logging.logger import get_logger
from core.steam.abandonment_issues import AbandonmentSelection, format_appid_list, parse_appid_list
from core.threading.manager import ThreadManager
from ui.tabs.shared_styles import STATUS_LABEL_STYLE, mark_label_annotation, show_status
from ui.tabs.steam_account import Shown, SteamAccount, account_of
from ui.widgets import StyledComboBox
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from core.settings.controls import Choice
    from core.settings.storage_paths import ProfileRef
    from core.settings.widget_settings import Game
    from ui.tabs.spec_page import Field
    from ui.tabs.widget_page import WidgetPage

logger = get_logger(__name__)


def _submit(work: Callable[[], Any], name: str, finished: Callable[[Any], None]) -> bool:
    """``finished`` hears the result, None where the work broke off. Whether it began."""
    def tell(task: Any) -> None:
        finished(task.result if task.success else None)

    try:
        ThreadManager.require_app_shared().submit_io_task(
            work, task_id=name, callback=lambda task: ThreadManager.run_on_ui_thread(lambda: tell(task)))
    except Exception as exc:
        logger.warning("[STEAM_TAB] %s could not start (%s)", name, type(exc).__name__)
        return False
    return True


def _cached_names(profile: "ProfileRef") -> tuple[tuple[str, ...], tuple[tuple[int, str], ...]]:
    from core.steam.abandonment_cache import load_owned_game_choices_from_cache
    from core.steam.achievement_pulse_cache import load_recent_game_titles_from_cache
    from core.steam.credentials import read_credential_metadata

    account = read_credential_metadata(profile=profile)
    if account is None:
        return (), ()
    key = account.profile_cache_key
    return (tuple(load_recent_game_titles_from_cache(profile_key=key, profile=profile) or ()),
            tuple(load_owned_game_choices_from_cache(profile_key=key, profile=profile) or ()))


class SteamGames(Shown):
    """The account's games as the cache has them, and the refresh of it. Another account, or none, has others."""

    def __init__(self, tab: QWidget, account: SteamAccount) -> None:
        super().__init__()
        self._profile = account.profile
        self._reads = 0
        self._answered = 0                                      # the last read that has ended: one is under way or not
        #: The titles last played, newest first, and every owned game with its title.
        self.recent: tuple[str, ...] = ()
        self.owned: tuple[tuple[int, str], ...] = ()
        #: How the refresh goes, in words and as a kind of ``show_status``; whether it is under way.
        self.said, self.look, self.busy = "", "pending", False
        account.changed.show_on(tab, self._read_anew)

    def _read_anew(self) -> None:
        if not self.busy:
            self.said = ""                                      # it was said of the account before this one
        self.read()

    def look_again(self) -> None:
        """The page was filled anew: the account may be another one since."""
        if self._answered == self._reads:
            self.read()

    def read(self) -> None:
        self._reads = turn = self._reads + 1

        def finished(names: Any) -> None:
            if turn == self._reads:                             # else a later one says it
                self._answered = turn
                self.recent, self.owned = names or ((), ())
                self.tell()
        if not _submit(lambda: _cached_names(self._profile), "steam_game_names", finished):
            finished(None)

    def _say(self, words: str, look: str, busy: bool = False) -> None:
        self.said, self.look, self.busy = words, look, busy
        self.tell()

    def refresh(self, selection: AbandonmentSelection, minutes: int) -> None:
        """Ask Steam for the library now, whatever the interval says."""
        profile = self._profile

        def work() -> Any:
            from core.steam.abandonment_cache import refresh_abandonment_cache
            from core.steam.credentials import (
                SteamCredentialError, clear_account_private_state, load_credentials, read_credential_metadata)

            try:
                credential = load_credentials(profile=profile)
            except SteamCredentialError:
                return None
            if credential is None:
                return None
            outcome = refresh_abandonment_cache(credential=credential, selection=selection, force=True,
                                                refresh_interval_minutes=minutes, profile=profile)
            if read_credential_metadata(profile=profile) is None:       # disconnected meanwhile: what this wrote goes too
                clear_account_private_state(profile=profile)
                return None
            return outcome

        def finished(outcome: Any) -> None:
            if outcome is not None and outcome.snapshot.owned_result.ok:
                self._say("Steam library refreshed successfully.", "success")
                self.read()
            else:
                self._say("Library refresh needs a working Steam connection or visible game details.", "warning")

        self._say("Refreshing the Steam library...", "pending", busy=True)
        if not _submit(work, "steam_abandonment_manual_refresh", finished):
            self._say("Could not start the Steam library refresh.", "error")


def games_of(tab: QWidget) -> SteamGames:
    """The Widgets tab's, read when Steam's page is first opened."""
    games = getattr(tab, "_steam_games", None)
    if games is None:
        games = tab._steam_games = SteamGames(tab, account_of(tab))
    return games


def add_recent_games(page: "WidgetPage", rows: QVBoxLayout, control: "Choice") -> "Field":
    """Which game, and behind each of the last ones its title."""
    choice, games = page.make(control), games_of(page._tab)
    page.add_labelled(rows, control.label, control.key, choice)

    def name_them() -> None:
        with QSignalBlocker(choice.widget):
            for index, words in enumerate(control.labels[:-1]):         # the last one is the game chosen by its number
                title = games.recent[index] if index < len(games.recent) else ""
                choice.widget.setItemText(index, f"{words} ({title})" if title else words)
    games.show_on(choice.widget, name_them)
    return choice


def add_pinned_game(page: "WidgetPage", rows: QVBoxLayout, control: "Game") -> "Field":
    """The account's games by title, found by any part of it; one that is not among them stands there by its number."""
    from ui.tabs.spec_page import Field

    box, games = StyledComboBox(), games_of(page._tab)
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    box.use_bounded_width(20)                                   # a long title never widens the row
    box.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    box.completer().setFilterMode(Qt.MatchFlag.MatchContains)

    def show(game: int | None) -> None:
        at = next((index for index in range(box.count()) if box.itemData(index) == game), -1)
        if at < 0:
            box.addItem(f"App {game}", game)
            at = box.count() - 1
        box.setCurrentIndex(at)

    def list_them() -> None:
        chosen = box.currentData()
        with QSignalBlocker(box):
            box.clear()
            box.addItem("Not set", None)
            for game, title in games.owned:
                box.addItem(title, game)
            show(chosen)
    games.show_on(box, list_them)
    # What was typed and named no game goes when the box is left: the chosen one is still the chosen one.
    box.lineEdit().editingFinished.connect(lambda: box.setEditText(box.itemText(box.currentIndex())))
    page.grey(box, control)
    field = Field(box, box.currentIndexChanged, show, box.currentData)
    page.add_labelled(rows, control.label, control.key, field)
    return field


class _GameNumbers(QLineEdit):
    """Games by their numbers. It says them when the writing ends, and then writes them in order."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._games: list[int] = []
        self.editingFinished.connect(lambda: self.show_these(parse_appid_list(self.text())))

    def show_these(self, games: Any) -> None:
        moved, self._games = list(games) != self._games, list(games)
        self.setText(format_appid_list(tuple(self._games)))
        if moved:
            self.changed.emit()

    def said(self) -> list[int]:
        return list(self._games)


def add_never_shown(page: "WidgetPage", rows: QVBoxLayout, control: "Game") -> "Field":
    from ui.tabs.spec_page import Field

    line = _GameNumbers()
    line.setPlaceholderText(control.placeholder)
    line.setMinimumWidth(260)
    line.setToolTip(control.tooltip)
    field = Field(line, line.changed, line.show_these, line.said)
    page.add_labelled(rows, control.label, control.key, field)
    return field


def _selection(said: dict[str, Any]) -> AbandonmentSelection:
    """Which game the card would choose, by what its page says now."""
    return AbandonmentSelection(
        mode=said["selection_mode"],
        pinned_appid=said["pinned_appid"],
        minimum_playtime_minutes=said["minimum_playtime_minutes"],
        preferred_max_playtime_minutes=said["preferred_max_playtime_hours"] * 60,
        preferred_max_unlocked_achievements=said["preferred_max_unlocked_achievements"],
        minimum_inactivity_days=said["minimum_inactivity_weeks"] * 7,
        preferred_minimum_inactivity_days=said["preferred_minimum_inactivity_weeks"] * 7,
        never_show_appids=tuple(said["never_show_appids"]),
    )


def add_library_refresh(page: "WidgetPage", rows: QVBoxLayout, _control: None) -> Callable[[], None]:
    games, status = games_of(page._tab), QLabel("")
    button = OutlinedButton("Refresh Steam Library", role="standard")
    button.setToolTip("Explicitly refresh owned and recent games through the shared Steam request policy.")
    button.clicked.connect(lambda: games.refresh(
        _selection(page.said()), page._tab.steam_page.field("refresh_minutes").said()))
    mark_label_annotation(status)
    status.setStyleSheet(STATUS_LABEL_STYLE)
    status.setWordWrap(True)
    line = QHBoxLayout()
    line.addWidget(button)
    line.addWidget(status, 1)
    rows.addLayout(line)

    def show() -> None:
        button.setEnabled(not games.busy)
        status.setText(games.said)
        if games.said:
            show_status(status, games.look)
    games.show_on(status, show)
    return games.look_again


__all__ = ["SteamGames", "add_library_refresh", "add_never_shown", "add_pinned_game", "add_recent_games", "games_of"]
