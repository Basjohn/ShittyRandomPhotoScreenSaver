"""What the Theme Studio's stage can show: its views and their pages. Qt-free; read by the Studio and by its preview
process.

A view is one product surface family, drawn by one owner in the preview process: ``settings`` (the real Settings window,
``preview_settings``) or ``display`` (the real display scene with its cards, ``preview_display``). A page is what that
owner opens: a Settings tab, or a set of cards.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

SETTINGS: Final = "settings"
DISPLAY: Final = "display"
#: The two shipped photographs a stage stands on (``preview_scene``).
BACKDROPS: Final = ("dark", "bright")


@dataclass(frozen=True, slots=True)
class PreviewPage:
    page_id: str
    title: str


@dataclass(frozen=True, slots=True)
class PreviewView:
    view_id: str
    title: str
    icon: str                       # a ``StudioIcon`` name
    help: str
    owner: str                      # SETTINGS or DISPLAY
    scope: str                      # the half of a theme it is drawn with (``parts.Bucket.scope``)
    pages: tuple[PreviewPage, ...]

    def page(self, page_id: str) -> PreviewPage:
        for page in self.pages:
            if page.page_id == page_id:
                return page
        raise ValueError(f"the {self.view_id} view has no page {page_id!r}")


VIEWS: Final[tuple[PreviewView, ...]] = (
    PreviewView("settings", "Settings", "grid", "The Settings window, drawn with this theme.", SETTINGS, "settings", (
        # The page ids are the Settings tabs' own keys (``ui.settings_tabs``).
        PreviewPage("themes", "Themes"),
        PreviewPage("widgets", "Widgets"),
        PreviewPage("display", "Display"),
        PreviewPage("transitions", "Transitions"),
        PreviewPage("accessibility", "Accessibility"),
        PreviewPage("about", "About"),
    )),
    PreviewView("cards", "Widgets", "copy", "The widget cards on a display, drawn with this theme.", DISPLAY, "widgets", (
        PreviewPage("everyday", "Everyday"),
        PreviewPage("news", "News & Steam"),
    )),
)


def preview_view(view_id: str) -> PreviewView:
    for view in VIEWS:
        if view.view_id == view_id:
            return view
    raise ValueError(f"no preview view {view_id!r}")


__all__ = ["BACKDROPS", "DISPLAY", "PreviewPage", "PreviewView", "SETTINGS", "VIEWS", "preview_view"]
