"""Made-up content for the widget cards, for pictures of them: no provider, account, network, timer or real person.

Two owners draw the product's own cards with it: Theme Studio's preview (``ui/studio/appearance/preview_display.py``)
and the Guided Setup picture builder (``tools/onboarding_preview_foundry.py``). ``SampleRuntimeManager`` stands in for a
display's ``WidgetRuntimeManager``: every family resolves, is admitted and laid out as in the product, and its model is
handed a ``SampleService`` where the product hands a provider. ``publish`` then gives each model its content through the
model's own provider callback.

A module that owns credentials or a network client is not imported here for the picture builder's cards (it refuses such
an import); the shapes of a Steam library's news come from one, and only the Theme Studio's preview draws those.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
import time
from types import SimpleNamespace
from typing import Any, Final

from rendering.widget_runtime_manager import WidgetRuntimeManager

#: The clocks' one time.
SAMPLE_TIME: Final = datetime(2026, 8, 25, 13, 24, 30)

SAMPLE_WEATHER: Final[Mapping[str, object]] = {
    "temperature": 22.4, "condition": "partly cloudy", "location": "Cape Town", "weather_code": 2,
    "is_day": 1, "precipitation_probability": 17, "humidity": 68, "windspeed": 12.6,
    "forecast": "Tomorrow: 19°C, light rain",
}

#: identity, name, application id, game, persona state, avatar colours
FRIENDS: Final = (
    ("nova", "Nova", 220, "Half-Life 2", 1, ("#5bd6ff", "#3152a4")),
    ("wren", "Wren", 1145360, "Hades", 1, ("#c995ff", "#6c3ca5")),
    ("kestrel", "Kestrel", 440, "Team Fortress 2", 1, ("#ffb86b", "#b75b42")),
    ("juniper", "Juniper", 753640, "Outer Wilds", 1, ("#7de0bc", "#227a69")),
    ("orbit", "Orbit", None, None, 1, ("#ffd572", "#a86835")),
    ("sable", "Sable", None, None, 3, ("#86a8ff", "#4a529f")),
    ("marlowe", "Marlowe", None, None, 2, ("#f28cb1", "#984269")),
    ("pixel", "Pixel", None, None, 0, ("#9fd478", "#477a3d")),
)

#: identity, title, publisher, picture colours
STORIES: Final = (
    ("story-1", "Coastal towns prepare for a record tide", "Harbour Post", ("#244c7e", "#65c5e8")),
    ("story-2", "New telescope images reveal a stellar nursery", "Sky Desk", ("#663f8c", "#e67d9f")),
    ("story-3", "Rail link reopens after a year of repairs", "Metro Wire", ("#2c706d", "#c6dc72")),
    ("story-4", "Local orchestra tours small mountain villages", "Valley Times", ("#8a4b2a", "#f2b26b")),
    ("story-5", "City parks add night-time lantern trails", "Harbour Post", ("#1f3a5a", "#9ab8d8")),
    ("story-6", "Volunteers restore a century-old lighthouse", "Coast Weekly", ("#3b2f5c", "#c79ad8")),
)

#: game, title, picture colours
FOLLOWED: Final = (
    ("Hades II", "Patch 1.2: The Night Market opens", ("#244c7e", "#65c5e8")),
    ("Outer Wilds", "Anniversary soundtrack", ("#663f8c", "#e67d9f")),
    ("Limbus Company", "Season 6 roadmap", ("#2c706d", "#c6dc72")),
    ("Factorio", "Space Age hotfix 2.0.21", ("#8a4b2a", "#f2b26b")),
)


# Pictures ---------------------------------------------------------------------------------------------------------------
def gradient_art(path: Path, size: tuple[int, int], stops: tuple[str, str], motif: int) -> Path:
    """A synthetic artwork thumbnail; never a real cover, photo or person. One that is there is left alone: a card may be
    reading it."""

    if path.exists():
        return path
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient

    image = QImage(size[0], size[1], QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0.0, 0.0, size[0], size[1])
        gradient.setColorAt(0.0, QColor(stops[0]))
        gradient.setColorAt(1.0, QColor(stops[1]))
        painter.fillRect(image.rect(), gradient)
        glow = QRadialGradient(QPointF(size[0] * (0.3 + 0.2 * (motif % 3)), size[1] * 0.38), size[1] * 0.55)
        glow.setColorAt(0.0, QColor(255, 244, 214, 190))
        glow.setColorAt(1.0, QColor(255, 244, 214, 0))
        painter.fillRect(image.rect(), glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(8, 12, 24, 120))
        base = size[1] * 0.72
        step = size[0] / 6.0
        for index in range(7):
            peak = base - size[1] * (0.12 + 0.1 * ((index * (motif + 2)) % 3))
            painter.drawPolygon([QPointF(step * (index - 1), size[1]), QPointF(step * index, peak),
                                 QPointF(step * (index + 1), size[1])])
    finally:
        painter.end()
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"could not save synthetic artwork {path.name}")
    return path


def track_art(path: Path, size: int = 480) -> Path:
    """The Media card's cover picture."""
    return gradient_art(path, (size, size), ("#27336e", "#e7678a"), 1)


def avatar_art(path: Path, stops: tuple[str, str]) -> Path:
    """A synthetic portrait silhouette; deliberately not any real identity. One that is there is left alone."""

    if path.exists():
        return path
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

    image = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0.0, 0.0, 96.0, 96.0)
        gradient.setColorAt(0.0, QColor(stops[0]))
        gradient.setColorAt(1.0, QColor(stops[1]))
        painter.fillRect(image.rect(), gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 215))
        painter.drawEllipse(QRectF(30.0, 18.0, 36.0, 36.0))
        painter.drawRoundedRect(QRectF(16.0, 58.0, 64.0, 50.0), 25.0, 25.0)
    finally:
        painter.end()
    if not image.save(str(path), "PNG"):
        raise RuntimeError(f"could not save synthetic avatar {path.name}")
    return path


def unsettled_images(item: Any) -> list[str]:
    """Visible Images under ``item`` still decoding, or artwork fades still pending."""

    unsettled: list[str] = []
    pending = [item]
    while pending:
        node = pending.pop()
        pending.extend(node.childItems())
        if not node.isVisible():
            continue
        if str(node.property("_pendingSource") or ""):
            unsettled.append(f"fade:{node.objectName() or node.metaObject().className()}")
            continue
        if not node.inherits("QQuickImageBase"):
            continue
        source = node.property("source")
        source = source.toString() if hasattr(source, "toString") else str(source or "")
        if not source:
            continue
        if node.property("progress") < 1.0:
            unsettled.append(f"loading:{node.objectName() or source}")
        elif node.property("paintedWidth") <= 0.0 and node.width() > 0.0:
            raise RuntimeError(f"preview image failed to decode: {node.objectName() or source}")
    return unsettled


# Content, in the shape each model's provider delivers it ------------------------------------------------------------------
def sample_now(_zone: Any = None) -> datetime:
    return SAMPLE_TIME


def media_snapshot(provider: str, artwork: Any, revision: int = 1) -> Any:
    """``artwork``: the decoded picture (a QImage)."""
    from core.media.media_controller import MediaPlaybackState, MediaTrackInfo
    from widgets.media_runtime import MediaRuntimeSnapshot, PreparedMediaArtwork

    return MediaRuntimeSnapshot(
        revision, provider,
        MediaTrackInfo(title="Neon Harbour", artist="The Quiet Arcade", album="Night Transit",
                       state=MediaPlaybackState.PLAYING, can_play_pause=True, can_next=True,
                       can_previous=True, can_seek=True, position_ms=84_000, duration_ms=231_000),
        PreparedMediaArtwork((1, "onboarding-preview-artwork"), artwork, 0.0))


def media_volume_snapshot(provider: str) -> Any:
    from widgets.media_volume_runtime import MediaVolumeRuntimeSnapshot

    return MediaVolumeRuntimeSnapshot(revision=1, provider=provider, browser_process=None,
                                      supported=True, available=True, level=0.68, source="preview")


def system_mute_snapshot() -> Any:
    from widgets.system_mute_runtime import SystemMuteRuntimeSnapshot

    return SystemMuteRuntimeSnapshot(revision=1, available=True, muted=False, source="preview")


def system_volume_snapshot(revision: int, level: float) -> Any:
    """What reveals the volume OSD: its first snapshot seeds the state, a later one that differs shows the card."""
    return SimpleNamespace(revision=revision, endpoint_token=1, available=True, volume=level,
                           muted=False, source="preview")


def reddit_posts(now: float) -> tuple[Any, ...]:
    from core.reddit_preparation import RedditPost

    return (
        RedditPost("Sunrise over the fjord, shot on my phone", "https://reddit.invalid/1", 2140, now - 25 * 60),
        RedditPost("Minimal dark mountains [3840x2160]", "https://reddit.invalid/2", 1310, now - 3 * 3600),
        RedditPost("Rainy neon street at night", "https://reddit.invalid/3", 980, now - 7 * 3600),
        RedditPost("Aurora above the cabin", "https://reddit.invalid/4", 760, now - 26 * 3600),
        RedditPost("Desert road, golden hour", "https://reddit.invalid/5", 540, now - 3 * 86400),
    )


def gmail_snapshot() -> Any:
    from core.gmail.gmail_client import EmailMetadata

    def email(identity: str, sender: str, subject: str, unread: bool, minute: int) -> EmailMetadata:
        return EmailMetadata(id=identity, thread_id=f"thread-{identity}", sender=sender, subject=subject,
                             date=datetime(2026, 8, 27, 14, minute, tzinfo=timezone.utc),
                             labels=("INBOX", "UNREAD") if unread else ("INBOX",), is_unread=unread,
                             provider="gmail_api")

    # The runtime snapshot's shape, without the credential-owning Gmail runtime module.
    return SimpleNamespace(revision=1, emails=(
        email("one", "Mira Holt <mira@example.invalid>", "Weekend photos are up", True, 42),
        email("two", "Book Club <club@example.invalid>", "Next month's pick", True, 30),
        email("three", "Build Bot <ci@example.invalid>", "Nightly build passed", True, 12),
        email("four", "Calendar <calendar@example.invalid>", "Dinner at 7 tomorrow", False, 3),
    ), unread_count=3, error=None, refreshing=False, source="preview")


def friend_pulse_content(art_dir: Path, capacity: int) -> tuple[Any, Any]:
    """The snapshot and its projection; the avatars are drawn into ``art_dir``."""
    from core.steam.friend_pulse import FriendPulseEntry, FriendPulseSnapshot, project_friend_pulse
    from core.steam.models import SteamResultStatus

    avatars = {identity: avatar_art(art_dir / f"avatar_{identity}.png", stops).resolve().as_uri()
               for identity, _name, _app, _game, _state, stops in FRIENDS}
    snapshot = FriendPulseSnapshot(status=SteamResultStatus.SUCCESS, authoritative=True, playing_count=4,
        online_count=7, entries=tuple(FriendPulseEntry(identity, name, app, game, persona_state=state)
                                      for identity, name, app, game, state, _stops in FRIENDS))
    return snapshot, project_friend_pulse(
        snapshot, privacy_mode="Rich", capacity=capacity, avatar_sources=avatars,
        friend_action_identities={entry.identity_fingerprint for entry in snapshot.entries})


def steam_art(path: Path, accent: str, size: tuple[int, int] = (360, 504)) -> Any:
    """A game's picture, as the Steam cards are given one: decoded."""
    from PySide6.QtGui import QImage

    return QImage(str(gradient_art(path, size, (accent, "#10141c"), 2)))


def abandonment_content(art_dir: Path) -> Any:
    from widgets.steam_abandonment_preparation import AbandonmentPreparedPresentation
    from widgets.steam_card_models import SteamCardField, SteamCardViewModel

    card = SteamCardViewModel(
        card_id="abandonment_issues", appid=753640, header="Abandonment Issues", title="Outer Wilds",
        subtitle="You Don't Even Remember Buying This One Do You?", metric_label="Last Visit",
        metric_value="18 MONTHS AGO", status="BACKLOG 03/19", accent="#de9d58",
        fields=(SteamCardField("playtime", "Played", "18h"),
                SteamCardField("achievements", "Achievements", "7 / 31"),
                SteamCardField("last_unlock", "Last Unlock", "14 MONTHS AGO"),
                SteamCardField("last_played", "Last Played", "14/02/2025")))
    path = art_dir / "abandonment_art.png"
    return AbandonmentPreparedPresentation(model=card, artwork=steam_art(path, "#8e4f2d"), artwork_identity=str(path),
                                           desaturation_bucket=0)


def achievement_content(art_dir: Path, *, connected: bool = True) -> Any:
    """``connected`` False: what the card shows of its cache while Steam wants signing in again."""
    from widgets.steam_achievement_preparation import AchievementPulsePreparedPresentation
    from widgets.steam_card_models import SteamCardField, SteamCardViewModel, with_stale_connection_info

    card = SteamCardViewModel(
        card_id="achievement_pulse", appid=367520, header="Achievement Pulse", title="Hollow Knight", subtitle="",
        metric_label="Unlocked", metric_value="42/63", status="Most Recent", accent="#c7d5e0",
        fields=(SteamCardField("total", "Total", "67%"), SteamCardField("playtime", "Playtime", "42h"),
                SteamCardField("previous", "Previous", "Outer Wilds"),
                SteamCardField("source", "Source", "Steam", False), SteamCardField("selected", "Selected", "Recent", False)),
        latest_unlocks=("Charmed", "Falsehood", "Passing of the Age"))
    if not connected:
        card = with_stale_connection_info(card, cache_age_seconds=3 * 86400.0)
    path, latest = art_dir / "achievement_art.png", art_dir / "achievement_latest.png"
    return AchievementPulsePreparedPresentation(
        model=card, artwork=steam_art(path, "#357ea7"), artwork_identity=str(path), artwork_key="sample",
        latest_artwork=steam_art(latest, "#be802d", (720, 344)), latest_artwork_identity=str(latest),
        latest_artwork_key="sample-unlock")


def followed_news(art_dir: Path) -> Any:
    from core.steam.games_followed_source import FollowedNewsSnapshot, FollowedNewsStory

    published = int(time.time())
    return FollowedNewsSnapshot("available", tuple(FollowedNewsStory(
        appid=10000 + at, gid=str(90000 + at), title=title, published_at=published - 3600 * (at + 1), feed_name="News",
        action_available=True, game_name=game, preview="A short preview of what the story says.",
        article_url=f"https://store.steampowered.com/news/app/{10000 + at}/view/{80000 + at}")
        for at, (game, title, _stops) in enumerate(FOLLOWED)), followed_count=42, checked_count=len(FOLLOWED),
        artwork_paths=tuple(str(gradient_art(art_dir / f"followed_{at}.png", (460, 215), stops, at))
                            for at, (_game, _title, stops) in enumerate(FOLLOWED)))


def system_stats_snapshot() -> Any:
    from core.gpu_load import driver_present
    from core.system_stats.source import CpuRamSample

    # The GPU's row as the card will have it here: a preview in place of the card must have its height.
    gpu = ("ok", 22.0, 1935, 118.0) if driver_present() else ("unavailable", None, None, None)
    return SimpleNamespace(revision=1, sample=CpuRamSample(
        "ok", 37.6, "ok", round(10.7 * 1024**3), round(31.9 * 1024**3), "ok", 28.4 * 3600.0, "ok",
        2.4 * 1024**2, 310.0 * 1024, *gpu))


def feed_result(art_dir: Path, first: int = 0) -> Any:
    """``first``: the story it begins with, so that several feeds beside each other differ."""
    from core.feeds.models import FeedDocument, FeedHealth, FeedItem, FeedRefreshResult, FeedSnapshot

    # The runtime artwork cache hands the model file URIs (core.feeds.artwork).
    artwork = tuple((identity, gradient_art(art_dir / f"{identity}.png", (640, 360), stops, index).resolve().as_uri())
                    for index, (identity, _title, _publisher, stops) in enumerate(STORIES))
    stories = STORIES[first:] + STORIES[:first]
    # Ages are relative to authoring time, so the card reads "2H AGO", not weeks.
    published = int(time.time())
    snapshot = FeedSnapshot(FeedDocument("World News", "https://news.invalid/", "rss", tuple(
        FeedItem(identity, title, summary="", author=publisher, published_at=published - 2400 * (index + 1))
        for index, (identity, title, publisher, _stops) in enumerate(stories))), fetched_at=published)
    return FeedRefreshResult("available", snapshot, FeedHealth(), local_artwork_by_item=artwork)


# Services ---------------------------------------------------------------------------------------------------------------
class SampleService:
    """A provider lease that does nothing: it answers what a model asks at activation and keeps its consumer.

    ``current``: what ``current_snapshot`` answers (the Media card's volume and mute leases are read that way);
    ``on_start``: called with the consumer when the model starts the service.
    """

    def __init__(self, on_start: Callable[[Any], None] | None = None, *, current: Any = None) -> None:
        self.consumer: Any = None
        self.location = ""
        self.config = SimpleNamespace(subreddit="")
        self._on_start = on_start
        self._current = current
        self._running = False

    def configure(self, _config: Any) -> None:
        return None

    def is_imap_backend(self) -> bool:
        return False                             # what a Gmail card asks: the ordinary sign-in

    def set_thread_manager(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def attach_consumer(self, consumer: Any) -> None:
        self.consumer = consumer

    def detach_consumer(self, consumer: Any = None) -> None:
        if consumer is None or consumer is self.consumer:
            self.consumer = None

    def start(self, *_args: Any, **_kwargs: Any) -> bool:
        self._running = True
        if self._on_start is not None and self.consumer is not None:
            self._on_start(self.consumer)
        return True

    def stop(self) -> None:
        self._running = False

    def retire(self) -> None:
        self.stop()
        self.consumer = None

    def is_running(self) -> bool:
        return self._running

    def is_settled(self) -> bool:
        return True

    def refresh(self, *_args: Any, **_kwargs: Any) -> bool:
        return False

    def request_refresh(self, *_args: Any, **_kwargs: Any) -> bool:
        return False

    def update_visible_range(self, _first: int, _last: int) -> bool:
        return True

    def current_snapshot(self) -> Any:
        return self._current

    def set_provider_runtime(self, *_args: Any, **_kwargs: Any) -> bool:
        return True

    def set_runtime_volume_source(self, *_args: Any) -> bool:
        return True

    def set_volume_optimistic(self, _level: float) -> bool:
        return True

    def seek_fraction(self, _fraction: float, *, execute: bool = True) -> bool:
        return bool(execute)

    def toggle_mute(self) -> bool:
        return True

    def on_presentation_fade_complete(self) -> None:
        return None

    def step_system_volume(self, _delta: float) -> float:
        return 0.5

    # Reddit and Weather hold their source on the service
    def set_subreddit(self, subreddit: str) -> None:
        self.config = SimpleNamespace(subreddit=str(subreddit or ""))

    def set_location(self, location: str) -> None:
        self.location = str(location or "")

    def has_cached_data(self) -> bool:
        return False

    def fetch_weather(self) -> None:
        return None


#: The families this module has content for, by runtime service id. Every feed shows the same stories.
SAMPLED_SERVICE_IDS: Final = frozenset({
    "reddit", "reddit2", "weather", "media", "spotify_volume", "mute_button", "system_audio_osd", "gmail", "friend_pulse",
    "achievement_pulse", "abandonment_issues", "steam_progress", "system_stats",
})


class SampleRuntimeManager(WidgetRuntimeManager):
    """A display's runtime manager whose services are ``SampleService``: no provider is built. ``art_dir`` takes the
    drawn pictures (the caller owns and deletes it)."""

    def __init__(self, art_dir: Path) -> None:
        super().__init__()
        self._art_dir = Path(art_dir)

    def _build_service(self, spec: Any, widget_id: str, widgets_config: Mapping[str, Any]) -> Any:
        if widget_id not in SAMPLED_SERVICE_IDS and not widget_id.startswith("feeds_"):
            return None                          # no content: the family is not presented (the product's own rule)
        if widget_id == "spotify_volume":
            media = widgets_config.get("media")
            provider = media.get("provider") if isinstance(media, Mapping) else None
            return SampleService(current=media_volume_snapshot(str(provider or "")))
        if widget_id == "mute_button":
            return SampleService(current=system_mute_snapshot())
        return SampleService()

    def publish(self) -> None:
        """Give every activated model its content (after the display's cards are bound)."""
        for widget_id in tuple(self._services):
            service = self.get_widget_service(widget_id)
            consumer = getattr(service, "consumer", None)
            if consumer is not None:
                self._publish_to(widget_id, consumer)

    def _publish_to(self, widget_id: str, model: Any) -> None:
        if widget_id == "weather":
            model.on_weather_state(dict(SAMPLE_WEATHER), from_cache=False)
        elif widget_id == "media":
            from PySide6.QtGui import QImage

            art = QImage(str(track_art(self._art_dir / "track.png")))
            model.on_media_runtime_snapshot(media_snapshot(model.config.provider, art))
        elif widget_id in ("reddit", "reddit2"):
            now = time.time()
            model.publish_posts(reddit_posts(now), now_ts=now)
        elif widget_id == "gmail":
            model.on_gmail_runtime_snapshot(gmail_snapshot())
        elif widget_id == "friend_pulse":
            model.on_friend_pulse_runtime_snapshot(*friend_pulse_content(self._art_dir, model.config.capacity))
        elif widget_id == "achievement_pulse":
            model.on_achievement_presentation(achievement_content(self._art_dir, connected=False), animate=False)
            model.request_achievement_fade()     # it waits, unseen, for its content
        elif widget_id == "abandonment_issues":
            model.on_abandonment_presentation(abandonment_content(self._art_dir), animate=False)
            model.request_abandonment_fade()
        elif widget_id == "steam_progress":
            model.on_games_followed_runtime_snapshot(followed_news(self._art_dir))
        elif widget_id == "system_audio_osd":
            model.on_system_mute_runtime_snapshot(system_volume_snapshot(1, 0.68))
        elif widget_id == "system_stats":
            model.on_system_stats_runtime_snapshot(system_stats_snapshot())
        elif widget_id.startswith("feeds_"):
            feeds = sorted(each for each in self._services if each.startswith("feeds_"))
            model.on_feed_runtime_result(feed_result(self._art_dir, feeds.index(widget_id) % len(STORIES)), from_cache=False)


__all__ = [
    "FOLLOWED", "FRIENDS", "SAMPLED_SERVICE_IDS", "SAMPLE_TIME", "SAMPLE_WEATHER", "STORIES", "SampleRuntimeManager",
    "SampleService", "abandonment_content", "achievement_content", "avatar_art", "feed_result", "followed_news",
    "friend_pulse_content", "gmail_snapshot", "gradient_art", "media_snapshot", "media_volume_snapshot", "reddit_posts",
    "sample_now", "steam_art", "system_mute_snapshot", "system_stats_snapshot", "system_volume_snapshot", "track_art",
    "unsettled_images",
]
