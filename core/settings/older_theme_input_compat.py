"""Persisted-input compatibility for the older theme pair's settings, which one conversion reads and nothing else does.

``ui/appearance_conversion.py`` turns them into the ``appearance`` root while a profile loads. While that waits as a whole
(``appearance.conversion`` is "") or for the chosen theme's file (``appearance.selected_id`` is still an older ID), they
are the only record of the user's earlier themes: whatever replaces the settings meanwhile, a Reset or a replace import,
keeps them. The next start then backs them up and lists the user's own themes, and the theme that was set stays the
choice (``Docs/Architecture/Persisted_Input_Compatibility.md``).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

OLDER_SETTINGS_KEYS = ("settings_theme_selection", "theme_favourites")    # under ``ui``
OLDER_WIDGET_ROOT = "widget_theme"
#: What ``appearance.conversion`` holds while the older themes wait to be converted.
CONVERSION_WAITS = ""


def is_older_theme_id(theme_id: Any) -> bool:
    """Whether ``theme_id`` names an older theme file. ``appearance`` remembers a choice or a favourite by it until that
    file is here."""
    return isinstance(theme_id, str) and theme_id.startswith(("file:", "mirror:", "widget:"))


def has_older_choice(ui: Any, widget_theme: Any) -> bool:
    """Whether a stored profile holds the older theme pair (without its favourites, which alone choose nothing)."""
    return widget_theme is not None or (isinstance(ui, Mapping) and OLDER_SETTINGS_KEYS[0] in ui)


def waiting_themes(read: Callable[[str], Any]) -> dict[str, dict[str, Any]]:
    """What must outlive a replacement of the settings ``read`` reads by root: {} unless a conversion waits. After it, the
    conversion waits as a whole."""
    appearance, ui, widgets = read("appearance"), read("ui"), read(OLDER_WIDGET_ROOT)
    if not isinstance(appearance, Mapping) or not (appearance.get("conversion") == CONVERSION_WAITS
                                                   or is_older_theme_id(appearance.get("selected_id"))):
        return {}
    older = {key: ui[key] for key in OLDER_SETTINGS_KEYS if key in ui} if isinstance(ui, Mapping) else {}
    return {"appearance": {"conversion": CONVERSION_WAITS}, **({"ui": older} if older else {}),
            **({OLDER_WIDGET_ROOT: dict(widgets)} if isinstance(widgets, Mapping) else {})}


def with_waiting_themes(read: Callable[[str], Any], kept: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The roots to store over the replaced settings ``read`` reads, each with what :func:`waiting_themes` kept."""
    return {root: {**(current if isinstance(current := read(root), Mapping) else {}), **values}
            for root, values in kept.items()}


__all__ = [
    "CONVERSION_WAITS", "OLDER_SETTINGS_KEYS", "OLDER_WIDGET_ROOT", "has_older_choice", "is_older_theme_id",
    "waiting_themes", "with_waiting_themes",
]
