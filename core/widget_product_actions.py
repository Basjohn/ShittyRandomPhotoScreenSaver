"""Presentation-neutral product consequences for retained family actions.

Retained QML/presentations emit semantic actions.  This module keeps the small
mapping/lifecycle consequences independently testable without giving QML, a
family adapter, or a retained presentation Settings/browser ownership.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from core.steam.links import SteamLinkTarget
from rendering.custom_layout_contract import normalize_screen_signature, saved_screen_signature_aliases

_CLOCK_WIDGET_IDS = frozenset({"clock", "clock2", "clock3"})
_CLOCK_DISPLAY_MODES = frozenset({"analog", "digital"})


def update_clock_display_mode_override(
    widgets: Mapping[str, Any],
    *,
    widget_id: str,
    display_identity: str,
    normalized_mode: str,
) -> tuple[dict[str, Any], bool]:
    """Return a detached widgets map with one per-display Clock mode override.

    The shared ``display_mode`` baseline is intentionally untouched.  Only the
    requested Clock instance's ``display_mode_overrides[screen_signature]`` is
    changed, preserving mixed analogue/digital state across displays.
    """

    normalized_widget_id = str(widget_id or "")
    identity = normalize_screen_signature(str(display_identity or "").strip())
    mode = str(normalized_mode or "").strip().lower()
    if normalized_widget_id not in _CLOCK_WIDGET_IDS:
        raise ValueError(f"unsupported Clock widget id: {normalized_widget_id!r}")
    if not identity:
        raise ValueError("Clock display identity must not be empty")
    if mode not in _CLOCK_DISPLAY_MODES:
        raise ValueError(f"unsupported Clock display mode: {mode!r}")

    result = dict(widgets) if isinstance(widgets, Mapping) else {}
    section_value = result.get(normalized_widget_id, {})
    section = dict(section_value) if isinstance(section_value, Mapping) else {}
    overrides_value = section.get("display_mode_overrides", {})
    overrides = (
        dict(overrides_value)
        if isinstance(overrides_value, Mapping)
        else {}
    )
    aliases = saved_screen_signature_aliases((identity,), overrides)
    old_keys = [key for key in aliases if key != identity and key in overrides]
    if overrides.get(identity) == mode and not old_keys:
        return result, False

    for key in old_keys:
        overrides.pop(key)
    overrides[identity] = mode
    section["display_mode_overrides"] = overrides
    result[normalized_widget_id] = section
    return result, True


def admitted_link(url: object) -> str:
    """*url* as a card may open it, or "" when it may not.

    Exactly two targets are admitted: an HTTP(S) page, and a BitTorrent magnet link that passes ``core.feeds.magnet``
    (opened by the user's registered torrent client). Cards show what a provider sent and Qt hands any scheme to the
    shell, so no other one ever reaches an opener. An HTTP(S) ``.torrent`` link opens in the browser like any page.
    """
    from urllib.parse import urlsplit

    normalized = str(url or "").strip()
    try:
        parsed = urlsplit(normalized)
    except ValueError:
        return ""
    scheme = parsed.scheme.casefold()
    if scheme == "magnet":
        from core.feeds.magnet import admitted_magnet_uri
        return normalized if admitted_magnet_uri(normalized) else ""
    return normalized if scheme in {"http", "https"} and parsed.hostname else ""


def dispatch_reddit_url_product_action(
    url: str,
    *,
    opener: Callable[[str], bool],
    request_saver_exit: Callable[[], None],
    interactive_build: bool,
) -> bool:
    """Execute a Reddit URL consequence exactly once.

    ``RedditPresentationModel`` admits only addresses its card shows; ``admitted_link`` only those a card may open.
    The injected opener owns direct-vs-secure-handoff policy.  A successful
    ordinary-saver handoff requests normal saver exit; Dashboard/diagnostic interactive
    builds remain running.  Helper readiness is deliberately not represented.
    """

    admitted = admitted_link(url)
    if not admitted or not bool(opener(admitted)):
        return False
    if not bool(interactive_build):
        request_saver_exit()
    return True


def dispatch_feed_url_product_action(
    url: str,
    *,
    opener: Callable[[str], bool],
    request_saver_exit: Callable[[], None],
    interactive_build: bool,
) -> bool:
    """Execute one already-admitted Feed item action (``admitted_link``)."""
    admitted = admitted_link(url)
    if not admitted or not bool(opener(admitted)):
        return False
    if not bool(interactive_build):
        request_saver_exit()
    return True


def dispatch_steam_link_product_action(
    target: SteamLinkTarget,
    *,
    opener: Callable[[SteamLinkTarget], bool],
    request_saver_exit: Callable[[], None],
    interactive_build: bool,
) -> bool:
    """Open one validated Steam action and own ordinary-saver exit semantics."""

    if not isinstance(target, SteamLinkTarget):
        return False
    if not bool(opener(target)):
        return False
    if not bool(interactive_build):
        request_saver_exit()
    return True


__all__ = [
    "admitted_link",
    "dispatch_feed_url_product_action",
    "dispatch_reddit_url_product_action",
    "dispatch_steam_link_product_action",
    "update_clock_display_mode_override",
]
