"""Steam's account on its page (``ui/tabs/steam_account.py``): what is under way outlives the page and ends with its owner,
and what is said of the account is true of what is stored. No browser, no network, no real account."""
from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QLabel, QPushButton, QWidget
from shiboken6 import Shiboken

import ui.tabs.steam_account as steam
from core.account_setup import controllers
from core.settings.storage_paths import StorageRoot
from core.steam.credentials import SteamCredentialPayload, get_storage_status, write_credential_metadata
from core.steam.models import SteamResultStatus
from core.steam.openid import SteamOpenIdLinkSession, SteamOpenIdResult
from core.threading.manager import ThreadManager
from core.settings.storage_paths import get_steam_credentials_file

pytestmark = pytest.mark.qt
ID, KEY = "76561197960265728", "A1B2C3D4E5F60718293A4B5C6D7E8F90"


class _Session:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def wait_for_result(self) -> SteamOpenIdResult:
        return SteamOpenIdResult(ID, "Linked.")


@pytest.fixture
def world(qt_app, tmp_path, monkeypatch):
    """The workers' tasks wait in ``tasks`` until the test lets one end; ``answer`` is what the user says to a popup."""
    root = StorageRoot(tmp_path)
    said = SimpleNamespace(root=root, tasks=[], sessions=[], opened=[], answer="open", asked=[], owner=QWidget())

    def begin(_controller):
        said.sessions.append(_Session())
        return said.sessions[-1], "https://steam.invalid/login"

    def popup(_parent, title, *_a, **_k):
        said.asked.append(title)
        return SimpleNamespace(exec=lambda: 0, result_value=said.answer)

    def question(_parent, title, *_a, **_k):
        said.asked.append(title)
        return said.answer() if callable(said.answer) else said.answer == "yes"
    popup.question = question
    monkeypatch.setattr(controllers.SteamConnectionController, "begin_identity_link", begin)
    monkeypatch.setattr(controllers, "validate_connection", lambda **_k: SimpleNamespace(status=SteamResultStatus.SUCCESS))
    monkeypatch.setattr(controllers, "save_credentials", lambda payload, profile: _store(root))
    monkeypatch.setattr(steam, "StyledPopup", popup)
    monkeypatch.setattr(steam, "on_secure_desktop", lambda: False)
    monkeypatch.setattr(steam, "open_url", lambda url, **_k: said.opened.append(url) or True)
    manager = SimpleNamespace(submit_io_task=lambda work, *, task_id, callback: said.tasks.append((work, callback)))
    monkeypatch.setattr(ThreadManager, "require_app_shared", classmethod(lambda _cls: manager))
    monkeypatch.setattr(ThreadManager, "run_on_ui_thread", staticmethod(lambda callback: callback()))
    yield said
    if Shiboken.isValid(said.owner):
        said.owner.deleteLater()


def _store(root: StorageRoot) -> None:
    """An account as it lies on the disk; nobody opens it."""
    write_credential_metadata(SteamCredentialPayload(api_key=KEY, profile_identifier=ID), profile=root)
    get_steam_credentials_file(root).write_bytes(b"sealed")


def _end(task) -> None:
    work, callback = task
    try:
        callback(SimpleNamespace(success=True, result=work()))
    except Exception:
        callback(SimpleNamespace(success=False, result=None))


class _Page(QWidget):
    """A page that shows the account."""

    def __init__(self, account: steam.SteamAccount) -> None:
        super().__init__()
        self.buttons = [QPushButton(self) for _ in range(3)]
        self.identity, self.key, self.feedback, self.access, self.status = (QLabel(self) for _ in range(5))
        steam.show_connection(account, steam.Connection(
            self.buttons[0], self.identity, self.buttons[1], self.key, self.buttons[2], self.feedback))
        steam.show_status_lines(account, self.access, self.status)

    def shown(self) -> tuple[bool, bool]:
        return self.identity.text() == "Connected", self.key.text() == "Connected"


def _saved(world) -> bool:
    return get_storage_status(profile=world.root).has_credentials


def test_disconnect_asks_first_and_does_what_the_user_said_yes_to(world):
    _store(world.root)
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    world.answer = "no"
    account.disconnect()
    assert world.asked and not world.tasks and _saved(world) and page.shown() == (True, True)

    def yes_as_the_page_dies() -> bool:
        Shiboken.delete(page)
        return True
    world.answer = yes_as_the_page_dies
    told = []
    account.changed.show_on(world.owner, lambda: told.append(_saved(world)))
    account.disconnect()
    _end(world.tasks.pop())
    assert not _saved(world) and told[-1] is False
    assert _Page(account).shown() == (False, False)


def test_a_yes_is_kept_even_when_the_whole_of_settings_went_with_the_popup(world):
    _store(world.root)
    account = steam.SteamAccount(world.owner, world.root)

    def yes_as_settings_dies() -> bool:
        Shiboken.delete(world.owner)
        return True
    world.answer = yes_as_settings_dies
    account.disconnect()
    _end(world.tasks.pop())
    assert not _saved(world)


def test_an_answer_that_comes_after_the_page_died_is_there_for_the_next_page(world):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.connect_id()
    Shiboken.delete(page)
    _end(world.tasks.pop())
    page = _Page(account)
    assert page.shown() == (True, False) and page.status.text()
    assert account.save_key(f" {KEY} ")
    assert not any(button.isEnabled() for button in page.buttons)       # nothing else can begin meanwhile
    Shiboken.delete(page)
    _end(world.tasks.pop())
    page = _Page(account)
    assert page.shown() == (True, True) and all(button.isEnabled() for button in page.buttons) and _saved(world)


def test_a_sign_in_given_up_in_the_browser_can_be_begun_again_at_once(world):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.connect_id()
    assert page.buttons[0].isEnabled()
    world.answer = "cancel"
    account.connect_id()                                                # looked at the popup only: the first goes on
    assert not world.sessions[0].closed
    world.answer = "open"
    account.connect_id()
    first, second = world.sessions
    assert first.closed and not second.closed and len(world.opened) == 2
    said = page.status.text()
    _end(world.tasks[0])                                                # what the first still says is nobody's
    assert page.status.text() == said and page.shown() == (False, False)
    _end(world.tasks[1])
    assert page.shown() == (True, False)


@pytest.mark.parametrize("saved", [True, False])
def test_a_failed_sign_in_says_whether_a_saved_connection_remains(world, saved):
    if saved:
        _store(world.root)
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    ready = page.access.text()
    account.connect_id()
    world.sessions[0].wait_for_result = lambda: None
    world.tasks[0][1](SimpleNamespace(success=True, result=SteamOpenIdResult(None, "Timed out.")))
    assert page.shown() == (saved, saved) and page.access.text() == ready
    assert page.status.text().startswith("Timed out.") and ("saved connection" in page.status.text()) is saved


def test_a_page_that_is_filled_again_shows_what_guided_setup_did(world):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.look_again()                                                # as the page is first filled
    _store(world.root)
    account.look_again()
    assert page.shown() == (True, True)
    get_steam_credentials_file(world.root).unlink()
    account.look_again()
    assert page.shown() == (False, False)


def test_a_page_that_is_filled_again_keeps_what_was_just_said(world):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.look_again()
    account.connect_id()
    waiting = page.status.text()
    account.look_again()
    assert page.status.text() == waiting
    _end(world.tasks.pop())
    linked = page.status.text()
    account.look_again()
    assert page.status.text() == linked and page.shown() == (True, False)
    account.save_key(KEY)
    testing = page.status.text()
    account.look_again()
    account.check()
    assert page.status.text() == testing


def test_a_new_sign_in_leaves_the_saved_connection_shown_as_it_is(world):
    _store(world.root)
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    ready = page.access.text()
    account.connect_id()
    _end(world.tasks.pop())
    assert page.shown() == (True, True) and page.access.text() == ready


@pytest.mark.parametrize("then", ["disconnect", "save_key"])
def test_a_sign_in_answered_after_something_else_was_done_changes_nothing(world, then):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.connect_id()
    _end(world.tasks.pop())
    account.connect_id()                                                # another one, answered too late
    late = world.tasks.pop()
    if then == "disconnect":
        world.answer = "yes"
        account.disconnect()
    else:
        assert account.save_key(KEY)
    _end(world.tasks.pop())
    said, shown = page.status.text(), page.shown()
    _end(late)
    assert (page.status.text(), page.shown()) == (said, shown) == (said, (then == "save_key",) * 2)


def test_a_check_says_what_is_missing(world):
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.check()
    assert not page.feedback.isHidden() and page.shown() == (False, False)
    account.connect_id()
    _end(world.tasks.pop())
    account.check()
    assert page.shown() == (True, False) and not page.feedback.isHidden()


def test_what_is_under_way_ends_with_its_owner(world):
    """The sign-in stops waiting, and a key still being tested then is not stored."""
    account = steam.SteamAccount(world.owner, world.root)
    account.connect_id()
    _end(world.tasks.pop())
    account.connect_id()
    waits = world.sessions[-1]
    account.end()
    assert waits.closed
    account = steam.SteamAccount(world.owner, world.root)
    account.connect_id()
    _end(world.tasks.pop())
    assert account.save_key(KEY)
    Shiboken.delete(world.owner)
    _end(world.tasks.pop())
    assert not _saved(world)


def test_the_key_stands_in_no_log_and_in_nothing_that_is_said(world, caplog):
    caplog.set_level("DEBUG")
    account = steam.SteamAccount(world.owner, world.root)
    page = _Page(account)
    account.connect_id()
    _end(world.tasks.pop())
    assert account.save_key(KEY)
    world.tasks.pop()[1](SimpleNamespace(success=False, result=None))
    said = [label.text() for label in page.findChildren(QLabel)]
    assert page.status.text() and KEY not in caplog.text + repr(vars(account)) + "".join(said)


def test_a_sign_in_that_could_never_return_says_so_and_asks_nothing(world, monkeypatch):
    """The hand-off from the saver's desktop opens the browser only after this process has gone."""
    monkeypatch.setattr(steam, "on_secure_desktop", lambda: True)
    account = steam.SteamAccount(world.owner, world.root)
    account.connect_id()
    assert account.said.message == steam.SIGN_IN_NEEDS_USER_DESKTOP and not world.asked and not world.sessions


def test_a_listener_that_is_closed_ends_its_wait(qt_app):
    session = SteamOpenIdLinkSession(timeout_seconds=30)
    session.start()
    ended = []
    waits = threading.Thread(target=lambda: ended.append(session.wait_for_result()), daemon=True)
    waits.start()
    session.close()
    waits.join(5)
    assert [result.success for result in ended] == [False]
