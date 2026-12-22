"""What the Theme Studio's stage can show: its views and their pages. Qt-free; read by the Studio and by its preview
process.

A view is one product surface family, drawn by one owner in the preview process: ``settings`` (the real Settings window,
``preview_settings``) or ``display`` (the real display scene with its cards, ``preview_display``). A page is what that
owner opens: a place in Settings, or a set of cards. A state is how the controls on it are shown.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

SETTINGS: Final = "settings"
DISPLAY: Final = "display"
#: How the controls of a page are shown: as nobody touches them, or as each is while it is used.
REST, HOVER, PRESSED, DISABLED = "rest", "hover", "pressed", "disabled"
STATE_TITLES: Final[Mapping[str, str]] = MappingProxyType({
    REST: "At Rest", HOVER: "Hover", PRESSED: "Pressed", DISABLED: "Disabled"})
#: The two shipped photographs a stage stands on (``preview_scene``).
BACKDROPS: Final = ("dark", "bright")


@dataclass(frozen=True, slots=True)
class PreviewPage:
    page_id: str
    title: str
    #: How the roles begin that this page is for: where they are looked for first.
    roles: tuple[str, ...] = ()

    def suits(self, role: str) -> int:
        """How well the page suits a role: the longest of ``roles`` it begins with."""
        return max((len(start) for start in self.roles if role.startswith(start)), default=0)


@dataclass(frozen=True, slots=True)
class PreviewView:
    view_id: str
    title: str
    icon: str                       # a ``StudioIcon`` name
    help: str
    owner: str                      # SETTINGS or DISPLAY
    scope: str                      # the half of a theme it is drawn with (``parts.Bucket.scope``)
    pages: tuple[PreviewPage, ...]
    states: tuple[str, ...] = (REST,)       # those its controls have, the first one at first

    def page(self, page_id: str) -> PreviewPage:
        for page in self.pages:
            if page.page_id == page_id:
                return page
        raise ValueError(f"the {self.view_id} view has no page {page_id!r}")


VIEWS: Final[tuple[PreviewView, ...]] = (
    PreviewView("settings", "Settings", "grid", "The Settings window, drawn with this theme.", SETTINGS, "settings", (
        # Where each is in Settings, and what is open on it: ``preview_settings``.
        PreviewPage("themes", "Themes"),
        PreviewPage("sources", "Sources"),
        PreviewPage("widgets", "Widgets"),
        PreviewPage("general", "General"),
        PreviewPage("visualizers", "Visualizers"),
        PreviewPage("quality", "3D Quality"),
        PreviewPage("accessibility", "Accessibility"),
        PreviewPage("about", "About"),
        PreviewPage("popups", "Popups"),
        PreviewPage("menus", "Lists & Menus"),
        PreviewPage("colours", "Colour Dialog"),
    ), tuple(STATE_TITLES)),
    PreviewView("cards", "Widgets", "copy", "The widget cards on a display, drawn with this theme.", DISPLAY, "widgets", (
        # The cards of each: ``preview_display``; what the last four have open over them: ``preview_over_cards``.
        PreviewPage("everyday", "Everyday"),
        PreviewPage("news", "News", ("feeds.", "feeds_news_")),
        PreviewPage("feeds", "Own Feeds", ("feeds_custom_", "reddit2.")),
        PreviewPage("steam", "Steam & System", (
            "steam.", "friend_pulse.", "achievement_pulse.", "abandonment_issues.", "steam_progress.", "system_stats.")),
        PreviewPage("in_use", "Card Menus", ("gmail.action.", "steam.tooltip.", "steam.info.")),
        PreviewPage("menu", "Context Menu", ("context.",)),
        PreviewPage("submenu", "Submenu", ("context.submenu.selected",)),
        PreviewPage("paused", "Paused", ("overlay.",)),
    )),
)


def preview_view(view_id: str) -> PreviewView:
    for view in VIEWS:
        if view.view_id == view_id:
            return view
    raise ValueError(f"no preview view {view_id!r}")


__all__ = ["BACKDROPS", "DISABLED", "DISPLAY", "HOVER", "PRESSED", "PreviewPage", "PreviewView", "REST", "SETTINGS",
           "STATE_TITLES", "VIEWS", "preview_view"]
