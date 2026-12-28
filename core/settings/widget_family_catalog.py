"""Presentation-neutral widget family capability catalog.

Application-level *capability activation* is distinct from a widget instance's
ordinary ``enabled`` checkbox. Settings lists one activation row per canonical
widget *family*, while ``WidgetRuntimeManager`` resolves families generically.
Both use this catalog to map a stable ``family_id`` to its member runtime widget
ids.

This module is the single source of truth for family membership. It imports no
QWidget/Quick/provider/renderer code, so ``core.settings.capability_activation``,
Settings SETUP, and the runtime can consult it without dragging in presentation
or family-implementation modules. Membership is environment-independent.

The Spotify visualizer participates in application-level capability activation
through this catalog (family ``visualizers``, which *requires* the ``media``
family). Its runtime/render ownership remains the dedicated visualizer subsystem; it does
NOT become an ordinary widget presentation family or move under
``WidgetRuntimeManager`` merely because it is catalogued here.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any



@dataclass(frozen=True)
class WidgetFamilyDescriptor:
    """Canonical application-level capability descriptor for a widget family."""

    family_id: str
    label: str
    member_widget_ids: tuple[str, ...]
    settings_section_id: str
    description: str = ""
    # Other capability families that must be activated for this one to be usable.
    # This is the single neutral dependency authority (e.g. Visualizers requires
    # Media); do not scatter per-family ``if family_id == ...`` checks elsewhere.
    required_family_ids: tuple[str, ...] = ()
    # The settings section whose ``enabled`` switches every member beside its own switch: Steam's, which is no card, and
    # Reddit's, which is the first card's own. Whether a widget is on is ``capability_activation.is_widget_switched_on``;
    # nothing else reads this rule.
    shared_switch_section: str | None = None


WIDGET_FAMILY_DESCRIPTORS: tuple[WidgetFamilyDescriptor, ...] = (
    WidgetFamilyDescriptor(
        family_id="clocks",
        label="Clocks",
        member_widget_ids=("clock", "clock2", "clock3"),
        settings_section_id="clock",
        description="Up to three digital or analog clocks with calendar, timezone and day/date.",
    ),
    WidgetFamilyDescriptor(
        family_id="weather",
        label="Weather",
        member_widget_ids=("weather",),
        settings_section_id="weather",
        description="Current conditions and forecast for a chosen location.",
    ),
    WidgetFamilyDescriptor(
        family_id="media",
        label="Media",
        member_widget_ids=("media", "spotify_volume", "mute_button"),
        settings_section_id="media",
        description="Now-playing card with artwork, playback controls, volume and progress.",
    ),
    WidgetFamilyDescriptor(
        family_id="visualizers",
        label="Visualizers",
        member_widget_ids=("spotify_visualizer",),
        settings_section_id="visualizers",
        description="Audio-reactive visualizer modes. Requires Media.",
        required_family_ids=("media",),
    ),
    WidgetFamilyDescriptor(
        family_id="reddit",
        label="Reddit",
        member_widget_ids=("reddit", "reddit2"),
        settings_section_id="reddit",
        shared_switch_section="reddit",
        description="Subreddit post feeds, with two independently configured instances.",
    ),
    WidgetFamilyDescriptor(
        family_id="feeds",
        label="Feeds",
        # Canonical product members only (each has defaults and a runtime
        # descriptor): four CUSTOM slots, then the NEWS categories.
        member_widget_ids=(
            "feeds_custom_1",
            "feeds_custom_2",
            "feeds_custom_3",
            "feeds_custom_4",
            "feeds_news_world",
            "feeds_news_us",
            "feeds_news_politics",
            "feeds_news_gaming",
            "feeds_news_tech",
            "feeds_news_anime",
        ),
        settings_section_id="feeds",
        description="Durable RSS/Atom feeds with bounded custom slots and curated news categories.",
    ),
    WidgetFamilyDescriptor(
        family_id="gmail",
        label="Gmail",
        member_widget_ids=("gmail",),
        settings_section_id="gmail",
        description="Unread inbox summary with sender, subject and timestamps.",
    ),
    WidgetFamilyDescriptor(
        family_id="steam",
        label="Steam",
        member_widget_ids=(
            "steam_progress",
            "achievement_pulse",
            "abandonment_issues",
            "friend_pulse",
        ),
        settings_section_id="steam",
        shared_switch_section="steam",
        description="Followed-game news, achievement pulse, abandonment and friend cards.",
    ),
    WidgetFamilyDescriptor(
        family_id="system_audio_osd",
        label="System Audio OSD",
        member_widget_ids=("system_audio_osd",),
        settings_section_id="system_audio_osd",
        description="Opt-in event-driven master-volume and mute on-screen display.",
    ),
    WidgetFamilyDescriptor(
        family_id="system_stats",
        label="System Stats",
        member_widget_ids=("system_stats",),
        settings_section_id="system_stats",
        description="Sparse whole-system CPU and memory usage card.",
    ),
)


# Settings-facing names for members of multi-member families. Single-member
# families use their family label; NEWS categories use ``core.feeds.news``.
# ``steam_progress`` is the retired persistence key Games You Follow still uses.
_MEMBER_LABELS: dict[str, str] = {
    "clock": "Clock",
    "clock2": "Clock 2",
    "clock3": "Clock 3",
    "media": "Media",
    "spotify_volume": "Volume",
    "mute_button": "Mute Button",
    "spotify_visualizer": "Visualizer",
    "reddit": "Reddit 1",
    "reddit2": "Reddit 2",
    "feeds_custom_1": "Custom 1",
    "feeds_custom_2": "Custom 2",
    "feeds_custom_3": "Custom 3",
    "feeds_custom_4": "Custom 4",
    "steam_progress": "Games You Follow",
    "achievement_pulse": "Achievement Pulse",
    "abandonment_issues": "Abandonment Issues",
    "friend_pulse": "Friend Pulse",
}


def get_widget_member_label(widget_id: str) -> str:
    """Return the one Settings-facing display name for a runtime widget id."""

    label = _MEMBER_LABELS.get(widget_id)
    if label is not None:
        return label
    from core.feeds.news import NEWS_CATEGORIES

    for category in NEWS_CATEGORIES:
        if category.widget_id == widget_id:
            return category.label
    for family in WIDGET_FAMILY_DESCRIPTORS:
        if family.member_widget_ids == (widget_id,):
            return family.label
    return widget_id.replace("_", " ").title()


def given_widget_names(widgets: Mapping[str, Any] | None) -> dict[str, str]:
    """The cards whose content the user chose, by what that is, as their own headers say it: a subreddit ("r/all"), a
    custom feed's name, the player. ``widgets`` is the settings map; every other card has its
    ``get_widget_member_label``."""

    from core.media.provider_registry import get_media_provider
    from core.reddit_preparation import subreddit_slug
    from core.settings.widget_settings import MEDIA

    def chosen(widget_id: str, key: str) -> str:
        section = widgets.get(widget_id) if isinstance(widgets, Mapping) else None
        return str(section.get(key) or "").strip() if isinstance(section, Mapping) else ""

    feeds = get_widget_family_descriptor("feeds").member_widget_ids
    names = {widget_id: chosen(widget_id, "name") for widget_id in feeds}
    for widget_id in get_widget_family_descriptor("reddit").member_widget_ids:
        slug = subreddit_slug(chosen(widget_id, "subreddit"))
        names[widget_id] = f"r/{slug}" if slug else ""
    player = get_media_provider(MEDIA.value(widgets, "provider")) if isinstance(widgets, Mapping) else None
    names["media"] = player.display_name.partition(" (")[0] if player is not None else ""
    return {widget_id: name for widget_id, name in names.items() if name}


def get_widget_family_catalog() -> tuple[WidgetFamilyDescriptor, ...]:
    """Return the full static family catalog."""

    return WIDGET_FAMILY_DESCRIPTORS


def get_widget_family_descriptors() -> tuple[WidgetFamilyDescriptor, ...]:
    """Return the widget family capabilities."""

    return WIDGET_FAMILY_DESCRIPTORS


def get_widget_family_descriptor(family_id: str) -> WidgetFamilyDescriptor | None:
    """Return one widget family descriptor by id."""

    if not isinstance(family_id, str) or not family_id:
        return None
    return _get_widget_family_descriptor_map().get(family_id)


@lru_cache(maxsize=1)
def _get_widget_family_descriptor_map() -> dict[str, WidgetFamilyDescriptor]:
    return {
        family.family_id: family
        for family in get_widget_family_descriptors()
    }


def get_family_id_for_widget(widget_id: str) -> str | None:
    """Return the stable family id that owns a runtime widget id, if any.

    ``spotify_visualizer`` is owned by the ``visualizers`` family (which requires
    the ``media`` family). Any widget not assigned to a capability family returns
    ``None``.
    """

    if not isinstance(widget_id, str) or not widget_id:
        return None
    return _get_widget_id_to_family_map().get(widget_id)


@lru_cache(maxsize=1)
def _get_widget_id_to_family_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for family in get_widget_family_descriptors():
        for widget_id in family.member_widget_ids:
            mapping[widget_id] = family.family_id
    return mapping
