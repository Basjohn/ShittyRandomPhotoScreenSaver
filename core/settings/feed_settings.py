"""The Settings of the Feed cards, each declared once (``core/settings/widget_settings.py`` says what comes of it): four of
the user's own and one for each news category, which brings its publishers from their catalogue (``core/feeds/news.py``)."""
from __future__ import annotations

from core.feeds.news import NEWS_CATEGORIES, news_category, news_providers_for
from core.settings.controls import Choice, FontFamily, Slider, Text, Toggle
from core.settings.section_spec import Checks, Folded, Note, Own, Several
from core.settings.widget_settings import CARD_COLOURS, Margin, Place, WidgetSettings, number, surface_material

_CARD_SIZE_TIP = (
    "How {what} the card is until you drag one of its sides in Edit Widget Layout. The square corners there make the "
    "whole card larger or smaller, with everything in it, and leave this number as it is.")


def _feed_card(widget_id: str, title: str, source: Folded, counts: str) -> WidgetSettings:
    """One Feed card, its own feed's or a news category's: they differ in ``source`` alone. ``counts``: its key there
    without which the card does not appear."""
    fold = _feed_fold(widget_id)
    return WidgetSettings(
        widget_id,
        title,
        Toggle("enabled", "", f"Enable {title}"),
        rows=(
            source,
            Folded(f"{fold}_content", "Content", (
                (Choice("view_mode", "Display Type:", ("grid", "list", "compact"), labels=("Grid", "List", "Compact Headlines")),
                 number("item_limit", "Max Items:", 3, 40, suffix="")),
                Checks("", (
                    Toggle("show_images", "", "Show Locally Cached Article Images"),
                    Toggle("show_subtitle", "", "Show Feed Subtitle",
                           "Show the feed/publisher title as small metadata below the branded header when it differs from "
                           "the configured name."),
                )),
            )),
            Folded(f"{fold}_layout", "Layout", (
                Place(stacks=("font_size", "preferred_width", "preferred_height", counts)),
                Margin(number("margin", "Margin:", 0, 300)),
                (FontFamily("font_family", "Font"), number("font_size", "Font Size", 8, 48)),
                (number("preferred_width", "Card Width:", 320, 1600, tooltip=_CARD_SIZE_TIP.format(what="wide")),
                 number("preferred_height", "Card Height:", 180, 1800, tooltip=_CARD_SIZE_TIP.format(what="tall"))),
            )),
            Folded(f"{fold}_appearance", "Appearance", (
                (Toggle("show_background", "", "Show Card Background"), surface_material()),
                Slider("bg_opacity", "Background Opacity:", 0.0, 1.0, percent=True, tick=10),
                Slider("border_opacity", "Border Opacity:", 0.0, 1.0, percent=True, tick=10),
            )),
        ),
        offpage=tuple(control for control in CARD_COLOURS if control.key in ("color", "bg_color", "border_color")),
        sizes=("preferred_width", "preferred_height", "font_size"),
    )


def _feed_fold(widget_id: str) -> str:
    """Under what the page remembers the card's heading; the ones inside it go on from there."""
    return widget_id.removeprefix("feeds_")


def _own_feed(number: int) -> WidgetSettings:
    widget_id = f"feeds_custom_{number}"
    return _feed_card(widget_id, f"Custom {number}", Folded(f"{_feed_fold(widget_id)}_source", "Source", (
        Text("name", "Name:", tooltip="The card's header title.", longest=80, wide=True),
        Own(Text("feed_url", "Feed URL:", "Feed or website address",
                 "An RSS, Atom or JSON Feed address, or a website address whose feed is found automatically. Nothing is "
                 "fetched while you type; TEST FEED checks it now.\nTwo slots with the same address share one fetch.",
                 longest=8192, wide=True),
            "ui.tabs.feed_rows:add_address"),
    )), "feed_url")


def _news_feed(widget_id: str) -> WidgetSettings:
    providers = news_providers_for(widget_id)
    publishers = Several("providers", tuple(one.provider_id for one in providers), tuple(one.display_name for one in providers))
    return _feed_card(widget_id, news_category(widget_id).label, Folded(f"{_feed_fold(widget_id)}_source", "Sources", (
        Own(publishers, "ui.tabs.feed_rows:add_publishers"),)), "providers")


OWN_FEEDS = tuple(_own_feed(number) for number in range(1, 5))
NEWS_FEEDS = tuple(_news_feed(category.widget_id) for category in NEWS_CATEGORIES)

#: What all the Feed cards share. It is no card and has no switch: each card has its own.
FEEDS = WidgetSettings(
    "feeds",
    "Feeds",
    None,
    rows=(
        number("refresh_minutes", "Refresh:", 5, 24 * 60, suffix=" min",
                tooltip="How often every enabled Feeds card checks its sources. All sources are checked together in one "
                        "pass; an unchanged feed costs one small conditional request. A failing source waits out its own "
                        "backoff instead."),
        *(Folded(key, title, (Note(words, wraps=True), *(Folded(_feed_fold(card.widget_id), card.title, (card,)) for card in cards)))
          for key, title, words, cards in (
              ("news", "News", "Built-in news categories from official publisher feeds that need no account.", NEWS_FEEDS),
              ("custom", "Custom", "Up to four custom feeds, each an RSS, Atom or JSON Feed address or a website address whose "
                                   "feed is found automatically.", OWN_FEEDS))),
    ),
)


__all__ = ["FEEDS", "NEWS_FEEDS", "OWN_FEEDS"]
