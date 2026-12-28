"""From a click on a card to what it opens: one route for every card's links, and the saver's exit behind it.

A card only says what was clicked. The display manager hands it a callback built with ``while_current``; whether the link
may open at all, how it opens and whether the app then leaves is decided here, the same for every card. Which way a link
takes to the user's browser is ``core.windows.secure_url_launcher``'s; what only a click needs is imported at the click.
"""
from __future__ import annotations

import weakref
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

from PySide6.QtGui import QGuiApplication

from core.logging.logger import get_logger
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from rendering.runtime_input import runtime_pointer_input_is_suppressed

logger = get_logger(__name__)


def while_current(manager: Any, route: Callable[..., Any]) -> Callable[..., Any]:
    """*route* for a card of the display generation *manager* shows now: ``route(manager, ...)`` while that generation is
    the one on the displays, else False and nothing done. The card keeps no manager alive."""
    manager_ref = weakref.ref(manager)
    generation = manager._runtime_generation

    def call(*args: Any) -> Any:
        live = manager_ref()
        if live is None or live._retired or live._runtime_generation != generation:
            return False
        return route(live, *args)

    return call


def family_adapters(manager: Any) -> Any:
    """What *manager*'s cards ask for, each tied to who does it."""
    from core.gmail.gmail_deeplinks import gmail_inbox_url
    from engine.clock_mode import store_clock_mode
    from rendering.quick.widgets.family_binder import default_ordinary_family_adapters

    return default_ordinary_family_adapters(**{name: while_current(manager, route) for name, route in {
        "clock_mode_toggle": store_clock_mode,
        "reddit_open_requested": lambda live, name, url: open_page(
            "reddit", name, url, live._on_exit_requested if _switch(live, "reddit", "exit_on_click") else _stay),
        "feed_open_requested": lambda live, name, url: open_page("feed", name, url, live._on_exit_requested),
        "steam_open_requested": lambda live, name, kind, value: open_steam(name, kind, value, live._on_exit_requested),
        "gmail_open_inbox_requested": lambda live: open_page(
            "gmail", "inbox", gmail_inbox_url(_setting(live, "gmail", "account_slot")), live._on_exit_requested),
        "gmail_browser_opened": lambda live: leave_after_link(live._on_exit_requested),
        "settings_target_requested": open_settings_at,
    }.items()})


def _setting(manager: Any, card: str, key: str) -> Any:
    """What the card on the displays was made with."""
    section = manager._widgets_config_snapshot.get(card)
    if isinstance(section, Mapping) and key in section:
        return section[key]
    return require_canonical_default(f"widgets.{card}.{key}")


def _switch(manager: Any, card: str, key: str) -> bool:
    """A switch as Settings shows it, also where a file edited by hand holds it as text."""
    return SettingsManager.to_bool(_setting(manager, card, key), default=require_canonical_default(f"widgets.{card}.{key}"))


def _stay() -> None:
    """The user opens several links before they leave (Reddit's "Exit Screensaver When Reddit Links Are Opened", off)."""


def open_settings_at(manager: Any, target: str) -> bool:
    """Settings, open where a card points."""
    if not target.strip() or not manager.layout_edit.ends_for_settings():
        return False
    manager.settings_target_requested.emit(target.strip())
    return True


def admitted_link(url: object) -> str:
    """*url* as a card may open it, or "" when it may not.

    Exactly two targets are admitted: an HTTP(S) page, and a BitTorrent magnet link that passes ``core.feeds.magnet``
    (opened by the user's registered torrent client). Cards show what a provider sent and Qt hands any scheme to the
    shell, so no other one ever reaches it. An HTTP(S) ``.torrent`` link opens in the browser like any page.
    """
    link = str(url or "").strip()
    try:
        parsed = urlsplit(link)
    except ValueError:
        return ""
    scheme = parsed.scheme.casefold()
    if scheme == "magnet":
        from core.feeds.magnet import admitted_magnet_uri

        return link if admitted_magnet_uri(link) else ""
    return link if scheme in {"http", "https"} and parsed.hostname else ""


def leave_after_link(request_exit: Callable[[], None]) -> None:
    """A link has opened: the saver leaves, so that the user sees it; the Dashboard stays."""
    from core.windows.secure_url_launcher import stays_after_link

    if not stays_after_link():
        request_exit()


def open_page(card: str, name: str, url: object, request_exit: Callable[[], None]) -> bool:
    """Open the page a card shows. *card* is its family and *name* which of its cards, for the log and the helper."""
    from core.windows.secure_url_launcher import open_url

    if _click_was_not_for_the_card(card, name):
        return False
    link = admitted_link(url)
    return bool(link) and _open(card, name, lambda: open_url(link, source=f"{card}:{name}"), request_exit)


def open_steam(name: str, kind: str, value: str, request_exit: Callable[[], None]) -> bool:
    """Do what a Steam card asks: open the client or the page it names, or copy a friend's Steam ID."""
    from core.steam.links import card_action_target
    from core.windows.secure_url_launcher import open_steam_target

    if _click_was_not_for_the_card("steam", name):
        return False
    kind = str(kind or "").strip().lower()
    if kind == "copy_steam_id":
        return _copy_steam_id(name, value)
    target = card_action_target(name, kind, value)
    if target is None:
        logger.warning("[STEAM] Rejected invalid external action widget=%s kind=%s", name, kind or "unknown")
        return False
    return _open("steam", name, lambda: open_steam_target(target, source=f"steam:{name}:{kind}"), request_exit)


def _open(card: str, name: str, open_link: Callable[[], bool], request_exit: Callable[[], None]) -> bool:
    if not open_link():
        return False
    leave_after_link(request_exit)
    logger.info("[%s] Link opened widget=%s", _log_tag(card), name)
    return True


def _click_was_not_for_the_card(card: str, name: str) -> bool:
    """The tap that picked a menu's row or closed Edit also reaches the card beneath it."""
    if not runtime_pointer_input_is_suppressed(f"{card}OpenRequested"):
        return False
    logger.info("[%s] Link suppressed across runtime/edit boundary widget=%s", _log_tag(card), name)
    return True


def _log_tag(card: str) -> str:
    return "FEEDS" if card == "feed" else card.upper()          # the log files sort by these tags


def _copy_steam_id(name: str, value: str) -> bool:
    from core.steam.links import normalize_steam_id

    steam_id = normalize_steam_id(value)
    if steam_id is None:
        logger.warning("[STEAM] Rejected invalid clipboard action widget=%s", name)
        return False
    try:
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False
        clipboard.setText(steam_id)
    except Exception:
        logger.warning("[STEAM] Clipboard action failed widget=%s", name, exc_info=True)
        return False
    logger.info("[STEAM] Copied private Friend Pulse identifier widget=%s", name)
    return True
