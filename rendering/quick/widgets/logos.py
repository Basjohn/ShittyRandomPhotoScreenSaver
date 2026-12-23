"""The logo each family's cards carry in their header, for the cards themselves and for a drawing of them."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ui.resources.assets import resource_url

STEAM_LOGO = resource_url("branding/logos/Steam_Logo_Cropped.png")
REDDIT_LOGO = resource_url("branding/logos/Reddit_Logo_C.png")
GMAIL_LOGO = resource_url("branding/logos/google-gmail.png")
SYSTEM_STATS_ICON = resource_url("widgets/system/system_stats_tools.svg")
WEATHER_ICON = resource_url("weather/presented/partly-cloudy-day.png")     # as the card draws it: seen on white too

_PROVIDER_LOGOS = {
    "spotify": "Spotify_Primary_Logo_RGB_Black.png",
    # A generic browser AUMID cannot prove the site. Never show a Spotify logo
    # for YouTube Music or any other tab selected through the browser fallback.
    "spotify_browser": "",
    "musicbee": "icons8-musicbee-96.png",
    "yt_music": "YouTube_Music_Icon_RGB.png",
    "apple_music": "Apple_Music_Icon_RGB.png",
}
_FAMILY_LOGOS = {"steam": STEAM_LOGO, "reddit": REDDIT_LOGO, "gmail": GMAIL_LOGO, "system_stats": SYSTEM_STATS_ICON,
                 "weather": WEATHER_ICON}


def provider_logo(provider: object) -> str:
    """The player's logo, or ""."""
    filename = _PROVIDER_LOGOS.get(str(provider or "").lower(), "")
    return resource_url(f"branding/logos/{filename}") if filename else ""


def widget_logo(widget_id: str, widgets: Mapping[str, Any], ink: tuple[int, int, int, int]) -> str:
    """The mark of ``widget_id``'s card with these settings, or "" (a clock, the Visualizer). A feed's is its name's
    letter, drawn in ``ink``."""
    from core.settings.widget_family_catalog import get_family_id_for_widget

    family_id = get_family_id_for_widget(widget_id)
    if family_id == "media":
        section = widgets.get("media")
        return provider_logo(section.get("provider") if isinstance(section, Mapping) else "")
    if family_id == "feeds":
        from .feeds import feed_mark

        return feed_mark(widgets, widget_id, ink)
    return _FAMILY_LOGOS.get(family_id or "", "")


__all__ = ["GMAIL_LOGO", "REDDIT_LOGO", "STEAM_LOGO", "SYSTEM_STATS_ICON", "WEATHER_ICON", "provider_logo",
           "widget_logo"]
