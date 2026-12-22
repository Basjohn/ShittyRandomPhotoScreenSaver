"""The active Appearance Theme: one document, published as its two projections or not at all.

The projections live with their readers (``ui/settings_theme_runtime.py``, ``ui/widget_theme_active.py``), which own
the subscriptions. This module owns the pair: it resolves both before it publishes either, and puts the first back when
the second one's listeners fail. ``ui/appearance_selection.py`` is its one production caller. A tool or test that sets a
projection on its own still gets a document here: the one that draws that pair.
"""
from __future__ import annotations

from ui.appearance_projection import appearance_from_projections, project_appearance
from ui.appearance_theme import AppearanceTheme
from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

#: (settings projection, widget projection, their document): valid while both projections are the active objects.
_active: tuple[object, object, AppearanceTheme] | None = None


def get_active_appearance() -> AppearanceTheme:
    global _active
    settings, widgets = get_active_settings_theme(), get_active_widget_theme()
    if _active is None or _active[0] is not settings or _active[1] is not widgets:
        _active = (settings, widgets, appearance_from_projections(settings, widgets))
    return _active[2]


def activate_appearance(theme: AppearanceTheme, *, force_refresh: bool = False) -> bool:
    """Make ``theme`` the active one; whether anything drawn changed. A failure leaves the previous pair active.
    ``force_refresh`` has the Settings renderers draw an unchanged theme again (the user's own density or borders
    changed under it)."""
    global _active
    if not isinstance(theme, AppearanceTheme):
        raise TypeError("the active appearance must be an AppearanceTheme")
    before = get_active_settings_theme()
    if theme is get_active_appearance():
        return set_active_settings_theme(before, force_refresh=force_refresh)
    settings, widgets = project_appearance(theme)
    changed = set_active_settings_theme(settings, force_refresh=force_refresh)
    try:
        changed = set_active_widget_theme(widgets) or changed
    except Exception:
        set_active_settings_theme(before)
        raise
    _active = (get_active_settings_theme(), get_active_widget_theme(), theme)
    return changed


__all__ = ["activate_appearance", "get_active_appearance"]
