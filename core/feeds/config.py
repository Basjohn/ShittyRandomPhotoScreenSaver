"""What a Feed card is made of, headless: its source, and what of its settings the source needs.

The settings themselves are ``FEEDS`` in ``core/settings/feed_settings.py``; the news publishers are in ``news.py``."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from core.settings.feed_settings import NEWS_FEEDS, OWN_FEEDS
from core.settings.widget_settings import WIDGET_SETTINGS

from .models import FeedSourceSpec, FeedViewMode
from .news import NewsProvider, news_category, news_providers_for
from .normalization import endpoint_fingerprint
from .transport import normalize_feed_address, validate_feed_url


CUSTOM_FEED_WIDGET_IDS = tuple(card.widget_id for card in OWN_FEEDS)
NEWS_WIDGET_IDS = tuple(card.widget_id for card in NEWS_FEEDS)
# Every FEEDS widget identity, CUSTOM slots first: the order admission and
# monogram ordinals follow.
FEED_WIDGET_IDS = CUSTOM_FEED_WIDGET_IDS + NEWS_WIDGET_IDS


def _shared(widget_id: str, value: Mapping[str, object] | None) -> tuple[Mapping[str, Any], dict[str, Any]]:
    """The card's settings, and those of them that every feed's config has."""
    values = WIDGET_SETTINGS[widget_id].read({widget_id: value})
    return values, {key: values[key] for key in ("enabled", "view_mode", "item_limit", "show_images", "show_subtitle")}


@dataclass(frozen=True)
class CustomFeedConfig:
    widget_id: str
    enabled: bool
    name: str
    feed_url: str
    view_mode: FeedViewMode
    item_limit: int
    show_images: bool
    show_subtitle: bool

    @classmethod
    def from_mapping(cls, widget_id: str, value: Mapping[str, object] | None) -> "CustomFeedConfig":
        if widget_id not in CUSTOM_FEED_WIDGET_IDS:
            raise ValueError(f"unknown custom feed slot: {widget_id!r}")
        values, shared = _shared(widget_id, value)
        # The address is stored as the user typed it; a bare host such as ``example.com`` means HTTPS.
        return cls(widget_id=widget_id, name=values["name"], feed_url=normalize_feed_address(values["feed_url"]), **shared)

    @property
    def configured(self) -> bool:
        try:
            validate_feed_url(self.feed_url)
        except ValueError:
            return False
        return True

    def source_spec(self) -> FeedSourceSpec:
        url = validate_feed_url(self.feed_url)
        fingerprint = endpoint_fingerprint(url)
        # Endpoint fingerprint is the CUSTOM acquisition identity. A slot changing
        # A -> B can never render A's cache, while two slots intentionally pointed
        # at the same endpoint share one durable snapshot/network cadence instead
        # of duplicating work. Presentation name/layout remain slot-owned.
        return FeedSourceSpec(
            source_id=f"custom:endpoint:{fingerprint}",
            url=url,
            cache_key=f"custom_endpoint_{fingerprint}",
            display_name=self.name,
            # Parsing/normalizing forty stories for a card that can only show a
            # dozen is pure GIL work.  Keep a modest twelve-story floor for
            # cache usefulness, but never normalize more than the configured
            # presentation can consume merely because the parser historically
            # used the global 40-item ceiling.
            max_items=max(12, self.item_limit),
        )


@dataclass(frozen=True)
class NewsFeedConfig:
    """One NEWS card; field-compatible with CUSTOM where shared."""

    widget_id: str
    category: str
    enabled: bool
    name: str
    providers: tuple[NewsProvider, ...]
    view_mode: FeedViewMode
    item_limit: int
    show_images: bool
    show_subtitle: bool

    @classmethod
    def from_mapping(cls, widget_id: str, value: Mapping[str, object] | None) -> "NewsFeedConfig":
        category = news_category(widget_id)
        values, shared = _shared(widget_id, value)
        providers = tuple(provider for provider in news_providers_for(widget_id) if provider.provider_id in values["providers"])
        return cls(widget_id=widget_id, category=category.category, name=category.label, providers=providers, **shared)

    @property
    def configured(self) -> bool:
        return bool(self.providers)


def feed_widget_config(
    widget_id: str, value: Mapping[str, object] | None
) -> "CustomFeedConfig | NewsFeedConfig":
    """The headless config of any FEEDS widget (CUSTOM slot or NEWS card)."""

    if widget_id in NEWS_WIDGET_IDS:
        return NewsFeedConfig.from_mapping(widget_id, value)
    return CustomFeedConfig.from_mapping(widget_id, value)
