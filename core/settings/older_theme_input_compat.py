"""Persisted-input compatibility for the older theme pair's settings, which one conversion reads and nothing else does.

``ui/appearance_conversion.py`` turns them into the ``appearance`` root while a profile loads. While that waits
(``appearance.conversion`` is ""), they are the only record of the user's earlier themes: whatever replaces the settings
meanwhile, a Reset or a replace import, keeps them. The next start then backs them up and lists the user's own themes,
and the theme that was set stays the choice (``Docs/Architecture/Persisted_Input_Compatibility.md``).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

OLDER_SETTINGS_KEYS = ("settings_theme_selection", "theme_favourites")    # under ``ui``
OLDER_WIDGET_ROOT = "widget_theme"
#: What ``appearance.conversion`` holds while the older themes wait to be converted.
CONVERSION_WAITS = ""


def waiting_themes(read: Callable[[str], Any]) -> dict[str, dict[str, Any]]:
    """What must outlive a replacement of the settings ``read`` reads by root: {} unless a conversion waits."""
    appearance, ui, widgets = read("appearance"), read("ui"), read(OLDER_WIDGET_ROOT)
    if not isinstance(appearance, Mapping) or appearance.get("conversion") != CONVERSION_WAITS:
        return {}
    older = {key: ui[key] for key in OLDER_SETTINGS_KEYS if key in ui} if isinstance(ui, Mapping) else {}
    return {"appearance": {"conversion": CONVERSION_WAITS}, **({"ui": older} if older else {}),
            **({OLDER_WIDGET_ROOT: dict(widgets)} if isinstance(widgets, Mapping) else {})}


def with_waiting_themes(read: Callable[[str], Any], kept: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The roots to store over the replaced settings ``read`` reads, each with what :func:`waiting_themes` kept."""
    return {root: {**(current if isinstance(current := read(root), Mapping) else {}), **values}
            for root, values in kept.items()}


__all__ = ["CONVERSION_WAITS", "OLDER_SETTINGS_KEYS", "OLDER_WIDGET_ROOT", "waiting_themes", "with_waiting_themes"]
