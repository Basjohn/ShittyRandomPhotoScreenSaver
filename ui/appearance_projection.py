"""The two projections of an Appearance Theme: what the native Settings window and the Quick scene read.

A projection is flat. Every role that is not a colour is resolved here, once, so a renderer reads one value and never
walks a chain (``theme.value("media.card.corners")``). The old ``.srtheme`` and ``.srwtheme`` readers build scopes and
project them here too, so a theme from any file reaches the renderers the same way.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ui.appearance_roles import SETTINGS_ROLES, WIDGET_ROLES, AppearanceRole, least_authored, resolve_roles
from ui.appearance_theme import AppearanceTheme, SettingsScope, WidgetScope
from ui.settings_theme_spec import SettingsThemeSpec
from ui.theme_semantics import is_light, widget_theme_is_light
from ui.widget_theme_spec import WidgetThemeSpec


def project_settings_scope(scope: SettingsScope, *, name: str) -> SettingsThemeSpec:
    return SettingsThemeSpec(name=name, backdrop=scope.backdrop, colors=scope.colors, shadows=scope.shadows,
                             gradients=scope.gradients, values=resolve_roles(SETTINGS_ROLES, scope.roles))


def project_widget_scope(scope: WidgetScope, *, theme_id: str, name: str, link: str | None = None) -> WidgetThemeSpec:
    light = is_light(scope.roles.get("text.tone"), scope.colors["card.text"], scope.colors["card.background"])
    # ``surface_material`` is ``card.material`` as the theme names it; None keeps "names none" apart from Normal.
    return WidgetThemeSpec(theme_id=theme_id, name=name, linked_settings_theme_id=link, colors=scope.colors,
                           surface_material=scope.roles.get("card.material"),
                           values=resolve_roles(WIDGET_ROLES, scope.roles, light=light))


def project_appearance(theme: AppearanceTheme) -> tuple[SettingsThemeSpec, WidgetThemeSpec]:
    """Both projections of one document, or an error before either exists."""
    return (project_settings_scope(theme.settings, name=theme.name),
            project_widget_scope(theme.widgets, theme_id=theme.theme_id, name=theme.name))


def _authored(table: Mapping[str, AppearanceRole], values: Mapping[str, Any], *, light: bool = False) -> dict[str, Any]:
    """The fewest authored roles that resolve to ``values``."""
    if values == resolve_roles(table, {}, light=light):
        return {}
    return least_authored(table, values, light=light)


def settings_scope_of(theme: SettingsThemeSpec) -> SettingsScope:
    return SettingsScope(backdrop=theme.backdrop, colors=theme.colors, shadows=theme.shadows,
                         gradients=theme.gradients, roles=_authored(SETTINGS_ROLES, theme.values))


def widget_scope_of(theme: WidgetThemeSpec) -> WidgetScope:
    roles = _authored(WIDGET_ROLES, theme.values, light=widget_theme_is_light(theme))
    if theme.surface_material is not None:
        roles["card.material"] = theme.surface_material
    return WidgetScope(colors=theme.colors, roles=roles)


def appearance_from_projections(settings: SettingsThemeSpec, widgets: WidgetThemeSpec, *,
                                theme_id: str | None = None, name: str | None = None) -> AppearanceTheme:
    """The document that draws exactly what this pair draws: how today's separately chosen themes feed the new one."""
    return AppearanceTheme(theme_id=theme_id or widgets.theme_id, name=name or settings.name,
                           settings=settings_scope_of(settings), widgets=widget_scope_of(widgets))


__all__ = [
    "appearance_from_projections", "project_appearance", "project_settings_scope", "project_widget_scope",
    "settings_scope_of", "widget_scope_of",
]
