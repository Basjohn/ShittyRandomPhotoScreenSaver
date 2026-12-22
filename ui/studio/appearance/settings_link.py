"""The Theme Studio from the Themes page: what it edits, where its preview keeps its files, and the way back.

Opening and closing it writes nothing: it starts on the document the stored choice draws (``resolve_stored_appearance``),
and the active theme stays the stored one throughout.
"""
from __future__ import annotations

from typing import Any

from ui.appearance_catalog import CUSTOM_APPEARANCE_ID


def _origin(theme_id: str) -> str:
    from ui.appearance_catalog import get_current_appearance_catalog

    if theme_id == CUSTOM_APPEARANCE_ID:
        return "Your Edited Copy"
    entry = get_current_appearance_catalog().entry_by_id(theme_id)
    if entry is None:
        return ""
    return "Built Into SRPSS" if entry.is_builtin else "Your Own Theme" if entry.user_owned else "Comes With SRPSS"


def preview_link_for(settings: Any):
    """A new preview process for this profile's Studio: this build's shipped themes, this process's graphics backend."""
    from core.settings.storage_paths import get_cache_dir
    from rendering.quick.bootstrap import active_quick_backend
    from ui.appearance_catalog import appearance_folders
    from ui.studio.appearance.preview_link import PreviewLink

    return PreviewLink(
        pipeline_cache=get_cache_dir(settings.get_storage_root() or settings.get_application_name()) / "theme_preview",
        themes=appearance_folders(settings).shipped, backend=active_quick_backend().api)


def open_theme_studio(page, *, surface_factory=None, presence=None, make_link=None):
    """Open (or raise) the one Studio over the Settings window ``page`` is in."""
    from ui.appearance_selection import resolve_stored_appearance
    from ui.studio.appearance.controller import AppearanceController
    from ui.studio.appearance.own_styles import own_styles
    from ui.studio.settings_entry import open_from_settings, settings_anchor, settings_motion, settings_presence
    from ui.studio.theme import studio_theme

    active = AppearanceController.active()
    if active is not None:
        active.raise_surface()
        return active
    settings = page._settings
    if surface_factory is None:
        from ui.studio.appearance.surface import AppearanceWindowSurface

        anchor = settings_anchor(page)
        surface_factory = lambda controller: AppearanceWindowSurface(controller, anchor=anchor)  # noqa: E731
    theme = resolve_stored_appearance(settings).theme
    controller = AppearanceController(
        theme, presence or settings_presence(page), surface_factory, origin=_origin(theme.theme_id),
        styles=own_styles(settings.get("widgets"), settings.get("ui")),
        make_link=make_link or (lambda: preview_link_for(settings)), theme_provider=studio_theme,
        motion=settings_motion(settings))
    return open_from_settings(page, controller)


__all__ = ["open_theme_studio", "preview_link_for"]
