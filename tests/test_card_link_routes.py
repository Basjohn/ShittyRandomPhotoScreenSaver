"""What a click on a card's link does, from the callback the display manager hands the card down to Qt, the helper's
queue and the saver's exit. Nothing is opened: Qt, the queue, the helper and the browser are recorders."""
from __future__ import annotations

import gc
from types import SimpleNamespace

import pytest
from PySide6.QtGui import QGuiApplication

from core import build_profile, platform_paths
from core.windows import secure_url_launcher
from engine import clock_mode
from engine.link_routes import family_adapters
from rendering import runtime_input
from rendering.quick.widgets import family_binder
from tests import _products
from tests._display_manager_doubles import show_widgets

STEAM_ID = "76561198000000001"
SAVER, DASHBOARD, DIAGNOSTIC, DIAGNOSTIC_ON_SECURE, LINUX_SAVER = (
    "saver", "dashboard", "diagnostic", "diagnostic on a secure desktop", "Linux saver")
STAYS = {DASHBOARD, DIAGNOSTIC}
OPENS_ITSELF = STAYS | {LINUX_SAVER}

# Each link a card can open: the callback, what the card says, the address and the label the helper's queue gets.
LINKS = {
    "reddit": ("reddit_open_requested", ("reddit2", "https://www.reddit.com/r/x/1"),
               "https://www.reddit.com/r/x/1", "reddit:reddit2"),
    "feed": ("feed_open_requested", ("feeds_custom_1", "https://example.test/a"),
             "https://example.test/a", "feed:feeds_custom_1"),
    "steam": ("steam_open_requested", ("friend_pulse", "friend_profile", STEAM_ID),
              f"https://steamcommunity.com/profiles/{STEAM_ID}", "steam:friend_pulse:friend_profile"),
    "gmail inbox": ("gmail_open_inbox_requested", (), "https://mail.google.com/mail/u/0/#inbox", "gmail:inbox"),
}


@pytest.fixture
def product(monkeypatch, qt_app):
    """The world outside the display manager; ``become`` chooses the program and desktop, ``refuse`` what fails."""
    world = SimpleNamespace(opened=[], queued=[], browser=[], refuse=set())

    def become(kind: str) -> None:
        _products.run_as(monkeypatch, _products.DASHBOARD if kind == DASHBOARD else _products.SCREENSAVER)
        for module in (build_profile, secure_url_launcher):
            monkeypatch.setattr(module, "is_diagnostic_build", lambda: kind in (DIAGNOSTIC, DIAGNOSTIC_ON_SECURE))
        monkeypatch.setattr(platform_paths, "IS_WINDOWS", kind != LINUX_SAVER)
        monkeypatch.setattr(secure_url_launcher, "is_interactive_user_desktop", lambda: kind in STAYS)

    monkeypatch.setenv("SESSIONNAME", "Console")
    monkeypatch.setattr(secure_url_launcher, "QDesktopServices", SimpleNamespace(
        openUrl=lambda url: "qt" not in world.refuse and (world.opened.append(url.toString()) or True)))
    monkeypatch.setattr(secure_url_launcher, "reddit_helper_bridge", SimpleNamespace(
        is_bridge_available=lambda: "queue" not in world.refuse,
        enqueue_url=lambda url, source: world.queued.append((url, source)) or True))
    monkeypatch.setattr(secure_url_launcher, "_wake_helper", lambda source: True)
    monkeypatch.setattr(secure_url_launcher.webbrowser, "open",
                        lambda url, new=0: "browser" not in world.refuse and (world.browser.append(url) or True))
    runtime_input.clear_runtime_pointer_input_suppression()
    world.become = become
    become(SAVER)
    yield world
    runtime_input.clear_runtime_pointer_input_suppression()


@pytest.fixture
def cards(monkeypatch, qt_app):
    """A display manager and the callbacks it hands its cards, with the exits it asks for."""
    from engine.display_manager import DisplayManager

    callbacks: dict = {}
    monkeypatch.setattr(family_binder, "default_ordinary_family_adapters", lambda **given: callbacks.update(given) or ())
    manager = DisplayManager()
    exits: list[bool] = []
    manager.exit_requested.connect(lambda: exits.append(True))
    family_adapters(manager)
    given = SimpleNamespace(manager=manager, exits=exits, click=lambda link: callbacks[LINKS[link][0]](*LINKS[link][1]),
                            call=lambda name, *args: callbacks[name](*args))
    del manager                                     # the namespace alone holds it: a test can let it go
    yield given


@pytest.mark.parametrize("kind", [SAVER, DASHBOARD, DIAGNOSTIC, DIAGNOSTIC_ON_SECURE, LINUX_SAVER])
@pytest.mark.parametrize("link", LINKS)
def test_a_link_opens_once_and_only_the_saver_leaves(product, cards, link, kind) -> None:
    product.become(kind)
    address, label = LINKS[link][2:]

    assert cards.click(link) is True
    if kind in OPENS_ITSELF:
        assert (product.opened, product.queued) == ([address], [])
    else:
        assert (product.opened, product.queued) == ([], [(address, f"scr_click_{label}")])
    assert product.browser == []
    assert len(cards.exits) == (0 if kind in STAYS else 1)


@pytest.mark.parametrize("link", LINKS)
def test_the_saver_stays_when_the_queue_refuses_the_link(product, cards, link) -> None:
    product.refuse.add("queue")
    assert cards.click(link) is False
    assert (product.opened, product.browser, cards.exits) == ([], [], [])


@pytest.mark.parametrize("kind", [DASHBOARD, LINUX_SAVER])
@pytest.mark.parametrize("link", LINKS)
def test_a_link_qt_refuses_goes_to_the_browser(product, cards, link, kind) -> None:
    product.become(kind)
    product.refuse.add("qt")
    product.refuse.add("browser")
    assert (cards.click(link), cards.exits) == (False, [])
    product.refuse.discard("browser")
    assert cards.click(link) is True
    assert (product.browser, product.queued) == ([LINKS[link][2]], [])
    assert len(cards.exits) == (0 if kind in STAYS else 1)


@pytest.mark.parametrize("kind, leaves", [(SAVER, True), (DASHBOARD, False), (DIAGNOSTIC, False),
                                          (DIAGNOSTIC_ON_SECURE, True), (LINUX_SAVER, True)])
def test_a_message_gmail_opened_itself_ends_the_saver(product, cards, kind, leaves) -> None:
    product.become(kind)
    cards.call("gmail_browser_opened")
    assert (len(cards.exits), product.queued) == (int(leaves), [])


@pytest.mark.parametrize("stored, leaves", [({}, True), ({"exit_on_click": True}, True), ({"exit_on_click": False}, False),
                                            ({"exit_on_click": "false"}, False)])
def test_reddits_switch_decides_whether_a_link_ends_the_saver(product, cards, stored, leaves) -> None:
    """Off, the saver stays and the next link opens too. Every other card's link ends it whatever Reddit's switch says."""
    show_widgets(cards.manager, {"reddit": stored})
    assert cards.click("reddit") is cards.click("reddit") is True
    assert (len(product.queued), len(cards.exits)) == (2, 2 if leaves else 0)
    assert cards.click("feed") is True
    assert len(cards.exits) == (3 if leaves else 1)


def test_the_inbox_is_the_chosen_accounts(product, cards) -> None:
    show_widgets(cards.manager, {"gmail": {"account_slot": "1"}})
    assert cards.click("gmail inbox") is True
    assert product.queued[0][0] == "https://mail.google.com/mail/u/1/#inbox"


@pytest.mark.parametrize("link", LINKS)
def test_a_link_clicked_while_the_app_exits_opens_nothing_more(product, cards, link) -> None:
    """The first link's exit retires the displays before the click returns, as the engine's stop does."""
    cards.manager.exit_requested.connect(cards.manager.retire_runtime)
    assert cards.click(link) is True
    assert cards.click(link) is False
    assert (len(product.queued), len(cards.exits)) == (1, 1)


@pytest.mark.parametrize("gone", ["retired", "another generation", "deleted"])
def test_cards_of_a_generation_that_is_gone_reach_nothing(product, cards, gone, monkeypatch) -> None:
    targets, modes = [], []
    cards.manager.settings_target_requested.connect(targets.append)
    monkeypatch.setattr(clock_mode, "store_clock_mode", lambda _manager, *mode: modes.append(mode))
    family_adapters(cards.manager)                                     # handed out anew, with that one
    cards.call("settings_target_requested", "weather_location")
    cards.call("clock_mode_toggle", "clock", "screen", "analog", None, {})
    assert (targets, len(modes)) == (["weather_location"], 1)          # control: it reaches both while it lives

    if gone == "retired":
        cards.manager._retired = True
    elif gone == "another generation":
        cards.manager._runtime_generation = (cards.manager._runtime_generation or 0) + 1
    else:
        del cards.manager
        gc.collect()
    for link in LINKS:
        assert cards.click(link) is False
    assert cards.call("settings_target_requested", "weather_location") is False
    cards.call("clock_mode_toggle", "clock", "screen", "digital", None, {})
    cards.call("gmail_browser_opened")
    assert (product.opened, product.queued, cards.exits, len(targets), len(modes)) == ([], [], [], 1, 1)


def test_a_steam_id_is_copied_and_nothing_is_opened(product, cards, monkeypatch) -> None:
    copied: list[str] = []
    monkeypatch.setattr(QGuiApplication, "clipboard", lambda: SimpleNamespace(setText=copied.append))
    assert cards.call("steam_open_requested", "friend_pulse", "copy_steam_id", STEAM_ID) is True
    assert cards.call("steam_open_requested", "friend_pulse", "copy_steam_id", "not-an-id") is False
    assert (copied, product.queued, cards.exits) == ([STEAM_ID], [], [])


def test_a_click_that_belongs_to_a_menu_opens_and_copies_nothing(product, cards, monkeypatch) -> None:
    copied: list[str] = []
    monkeypatch.setattr(QGuiApplication, "clipboard", lambda: SimpleNamespace(setText=copied.append))
    runtime_input.suppress_runtime_pointer_input(60_000, reason="test")
    for link in LINKS:
        assert cards.click(link) is False
    assert cards.call("steam_open_requested", "friend_pulse", "copy_steam_id", STEAM_ID) is False
    assert (product.queued, cards.exits, copied) == ([], [], [])


NEWS = "https://store.steampowered.com/news/app/620/"


@pytest.mark.parametrize("card, kind, value, address", [
    ("friend_pulse", "friend_message", STEAM_ID, f"https://steamcommunity.com/profiles/{STEAM_ID}"),
    ("steam_progress", "store", "620", "https://store.steampowered.com/app/620/"),
    ("steam_progress", "news_hub", NEWS, NEWS),
    ("steam_progress", "news_article", f"{NEWS}view/123", f"{NEWS}view/123"),
    ("steam_progress", "news_article", "https://steamcommunity.com/app/620/announcements/detail/9",
     "https://steamcommunity.com/app/620/announcements/detail/9"),
    ("steam_progress", "news_article", "https://steamcommunity.com/games/portal2/announcements/detail/9",
     "https://steamcommunity.com/games/portal2/announcements/detail/9"),
    ("steam_progress", "news_article", "https://store.steampowered.com/news/externalpost/PC%20Gamer/77",
     "https://store.steampowered.com/news/externalpost/PC%20Gamer/77"),
    ("friend_pulse", "news_hub", NEWS, None),                                       # news belongs to one card only
    ("friend_pulse", "news_article", f"{NEWS}view/123", None),
    ("steam_progress", "news_hub", f"{NEWS}?x=1", None),
    ("steam_progress", "news_article", "https://example.test/news/app/620/view/123", None),
    ("steam_progress", "store", "portal", None),
    ("friend_pulse", "friend_profile", "me", None),
    ("friend_pulse", "launch", "620", None),
])
def test_steam_opens_only_addresses_it_can_vouch_for(product, cards, card, kind, value, address) -> None:
    assert cards.call("steam_open_requested", card, kind, value) is (address is not None)
    assert [url for url, _label in product.queued] == ([address] if address else [])
    assert len(cards.exits) == (1 if address else 0)


@pytest.mark.parametrize("address", ["", "   ", "file:///C:/Windows/notepad.exe", "ms-settings:privacy",
                                     "javascript:alert(1)", "https:///no-host", "magnet:?dn=x"])
@pytest.mark.parametrize("name, card", [("feed_open_requested", "feeds_custom_1"), ("reddit_open_requested", "reddit")])
def test_a_card_opens_only_web_pages_and_sound_magnets(product, cards, name, card, address) -> None:
    """Both cards show what a provider sent, and Qt hands any scheme to the shell."""
    product.become(DASHBOARD)
    assert cards.call(name, card, address) is False
    assert (product.opened, product.browser) == ([], [])


@pytest.mark.parametrize("link", LINKS)
def test_choosing_settings_in_the_menu_does_not_open_the_link_beneath_it(product, cards, link) -> None:
    """Qt Quick's tap handlers share their grabs: the release that picks a menu's row is also a tap on the card under
    it. Choosing Settings opened a Reddit post that way."""
    asked: list[bool] = []
    cards.manager.settings_requested.connect(lambda: asked.append(True))
    assert cards.manager.context_menus.act(SimpleNamespace(), "settings", "") is True
    assert cards.click(link) is False
    assert (asked, product.queued, cards.exits) == ([True], [], [])
