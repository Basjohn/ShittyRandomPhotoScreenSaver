"""Which runtime service each widget id has, and how it is built from the settings.

``WidgetRuntimeManager`` owns the services and knows no family; what is particular to one is here. A service holds a
card's provider, cache and cadence apart from its picture. Construction does no provider, network or file work: that
starts when the card's model is activated.

Weather, each Reddit member, Achievement Pulse and Abandonment Issues have a service of their own per card and display.
Media, its application volume, the system mute, Gmail, Friend Pulse, System Stats, the feeds and Games You Follow have
one lease per display on an owner all displays of a runtime generation share (``widgets/runtime_lease.py``).

A provider's module is imported in its build function, so a family that is never shown is never loaded.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional

from core.settings.default_contract import require_canonical_default


@dataclass(frozen=True)
class RuntimeServiceSpec:
    """One widget id's service.

    ``build(widget_id, widgets_config)`` makes it, or returns None when there is nothing to serve. ``setter`` is the
    method of the card's model that takes it; the model uses it and never owns it. Its owner ends it with ``retire()``.
    """

    build: Callable[[str, Mapping[str, Any]], Any]
    setter: str = "set_runtime_service"


def _section(widgets_config: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    values = widgets_config.get(name, {})
    return values if isinstance(values, Mapping) else {}


def _build_reddit_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from core.reddit_post_provider import build_reddit_post_provider
    from widgets.reddit_runtime import RedditRuntimeConfig, RedditRuntimeService

    values = _section(widgets_config, widget_id)
    # A member's own provider wins; ``reddit2`` otherwise has the family's. None is the default provider.
    provider_id = values.get("provider")
    if provider_id is None and widget_id == "reddit2":
        provider_id = _section(widgets_config, "reddit").get("provider")
    return RedditRuntimeService(
        config=RedditRuntimeConfig.from_mapping(values, widget_id=widget_id),
        provider=build_reddit_post_provider(provider_id),
    )


def _build_weather_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from widgets.weather_runtime import WeatherRuntimeService

    return WeatherRuntimeService()


def _build_feed_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    """A CUSTOM slot gets one lease; a NEWS card gets one per selected provider on the same shared family owner."""
    from core.feeds.config import feed_widget_config, feeds_refresh_minutes
    from core.feeds.news import NewsFeedConfig
    from widgets.feed_runtime import (
        FeedRuntimeConfig,
        FeedRuntimeLease,
        NewsRuntimeConfig,
        NewsRuntimeService,
    )

    config = feed_widget_config(widget_id, _section(widgets_config, widget_id))
    if not config.configured:
        return None
    refresh_minutes = feeds_refresh_minutes(widgets_config)
    if isinstance(config, NewsFeedConfig):
        return NewsRuntimeService(config=NewsRuntimeConfig.from_news(config, refresh_minutes))
    return FeedRuntimeLease(config=FeedRuntimeConfig.from_custom(config, refresh_minutes))


def _build_abandonment_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    # The model configures it when it takes it, so the settings are read in one place.
    from widgets.steam_abandonment_runtime import AbandonmentRuntimeService

    return AbandonmentRuntimeService()


def _build_achievement_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    # The model configures it when it takes it, so the settings are read in one place.
    from widgets.steam_achievement_runtime import AchievementPulseRuntimeService

    return AchievementPulseRuntimeService()


def _build_friend_pulse_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from core.settings.default_contract import require_canonical_default
    from widgets.friend_pulse_runtime import (
        FriendPulseRuntimeConfig,
        FriendPulseRuntimeService,
    )

    shared, card = _section(widgets_config, "steam"), _section(widgets_config, widget_id)
    defaults = require_canonical_default("widgets.friend_pulse")
    if not isinstance(defaults, Mapping):
        raise TypeError("Canonical Friend Pulse defaults must be a mapping")
    return FriendPulseRuntimeService(
        config=FriendPulseRuntimeConfig(
            refresh_minutes=shared.get("refresh_minutes", 6),
            privacy_mode=shared.get("privacy_mode", "Rich"),
            capacity=card.get("visible_row_capacity", defaults["visible_row_capacity"]),
        )
    )


def _build_system_stats_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from core.settings.default_contract import require_canonical_default
    from widgets.system_stats_runtime import SystemStatsRuntimeService

    values = _section(widgets_config, "system_stats")

    def stored(name: str) -> Any:
        return values[name] if name in values else require_canonical_default(f"widgets.system_stats.{name}")

    def selected(name: str) -> bool:
        return bool(stored(name))

    metric_selection = {
        "sample_cpu": selected("show_cpu"),
        "sample_memory": selected("show_memory"),
        "sample_uptime": selected("show_uptime"),
        "sample_network": selected("show_network"),
        "sample_gpu": selected("show_gpu"),
    }

    def source_factory():
        from core.system_stats.source import WholeSystemCpuRamSource

        return WholeSystemCpuRamSource(**metric_selection)

    return SystemStatsRuntimeService(
        source_factory=source_factory,
        sample_interval_seconds=stored("sample_interval_seconds"),
    )


def _media_provider(widgets_config: Mapping[str, Any]) -> str:
    from core.media.provider_registry import preserve_provider_setting

    return preserve_provider_setting(
        _section(widgets_config, "media").get("provider", require_canonical_default("widgets.media.provider")))


def _build_media_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from widgets.media_runtime import MediaRuntimeService

    return MediaRuntimeService(provider=_media_provider(widgets_config))


def build_playback_lease(widgets_config: Mapping[str, Any]) -> Any:
    """The Visualizer's share in the Media runtime, for the provider the Media cards use: whether music plays."""
    from widgets.media_runtime import MediaPlaybackLease

    return MediaPlaybackLease(provider=_media_provider(widgets_config))


def _build_gmail_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from widgets.gmail_runtime import GmailRuntimeConfig, GmailRuntimeService

    return GmailRuntimeService(config=GmailRuntimeConfig.from_mapping(_section(widgets_config, widget_id)))


def _build_media_volume_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from widgets.media_volume_runtime import MediaVolumeRuntimeService

    return MediaVolumeRuntimeService(provider=_media_provider(widgets_config))


def _build_system_mute_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from widgets.system_mute_runtime import SystemMuteRuntimeService

    return SystemMuteRuntimeService()


def _build_followed_service(widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
    from core.settings.default_contract import require_canonical_default
    from widgets.steam_followed_runtime import FollowedRuntimeConfig, FollowedRuntimeLease

    default = require_canonical_default("widgets.steam.refresh_minutes")
    try:
        interval = int(_section(widgets_config, "steam").get("refresh_minutes", default))
    except (TypeError, ValueError):
        interval = int(default)
    return FollowedRuntimeLease(config=FollowedRuntimeConfig(interval))


_REDDIT_SERVICE_SPEC = RuntimeServiceSpec(_build_reddit_service)
_FEED_SERVICE_SPEC = RuntimeServiceSpec(_build_feed_service)
_FOLLOWED_SERVICE_SPEC = RuntimeServiceSpec(_build_followed_service)
_SYSTEM_MUTE_SERVICE_SPEC = RuntimeServiceSpec(_build_system_mute_service, "set_system_mute_runtime_service")

_RUNTIME_SERVICE_SPECS: dict[str, RuntimeServiceSpec] = {
    "reddit": _REDDIT_SERVICE_SPEC,
    "reddit2": _REDDIT_SERVICE_SPEC,
    "feeds_custom_1": _FEED_SERVICE_SPEC,
    "feeds_custom_2": _FEED_SERVICE_SPEC,
    "feeds_custom_3": _FEED_SERVICE_SPEC,
    "feeds_custom_4": _FEED_SERVICE_SPEC,
    "feeds_news_world": _FEED_SERVICE_SPEC,
    "feeds_news_us": _FEED_SERVICE_SPEC,
    "feeds_news_politics": _FEED_SERVICE_SPEC,
    "feeds_news_gaming": _FEED_SERVICE_SPEC,
    "feeds_news_tech": _FEED_SERVICE_SPEC,
    "feeds_news_anime": _FEED_SERVICE_SPEC,
    "weather": RuntimeServiceSpec(_build_weather_service),
    "media": RuntimeServiceSpec(_build_media_service),
    "spotify_volume": RuntimeServiceSpec(_build_media_volume_service, "set_volume_runtime_service"),
    "mute_button": _SYSTEM_MUTE_SERVICE_SPEC,
    "system_audio_osd": _SYSTEM_MUTE_SERVICE_SPEC,
    "gmail": RuntimeServiceSpec(_build_gmail_service),
    "abandonment_issues": RuntimeServiceSpec(_build_abandonment_service),
    "achievement_pulse": RuntimeServiceSpec(_build_achievement_service, "set_achievement_runtime_service"),
    "friend_pulse": RuntimeServiceSpec(_build_friend_pulse_service),
    "steam_progress": _FOLLOWED_SERVICE_SPEC,
    "system_stats": RuntimeServiceSpec(_build_system_stats_service),
}


# A retained presentation normally owns the service with the same widget id.
# Media is the deliberate exception: one visible card consumes three neutral
# leases. Keep that family-specific knowledge in this registry boundary rather
# than teaching generic retained-layout code about Media internals.
_PRESENTATION_RUNTIME_SERVICE_IDS: dict[str, tuple[str, ...]] = {
    "media": ("media", "spotify_volume", "mute_button"),
}


def get_runtime_service_spec(widget_id: str) -> Optional[RuntimeServiceSpec]:
    """Return the runtime-service spec for a widget id, or None if it owns none."""
    if not isinstance(widget_id, str) or not widget_id:
        return None
    return _RUNTIME_SERVICE_SPECS.get(widget_id)


def get_runtime_service_ids_for_presentation(widget_id: str) -> tuple[str, ...]:
    """Return neutral service ids owned by one retained presentation identity."""

    identity = str(widget_id or "").strip()
    if not identity:
        return ()
    grouped = _PRESENTATION_RUNTIME_SERVICE_IDS.get(identity)
    if grouped is not None:
        return grouped
    return (identity,) if identity in _RUNTIME_SERVICE_SPECS else ()
