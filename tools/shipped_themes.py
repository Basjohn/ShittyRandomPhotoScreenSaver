"""The shipped Appearance Themes as the capture tools want them: each document with the Settings projection it draws."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ui.appearance_catalog import AppearanceFolders, build_appearance_catalog
from ui.appearance_projection import project_appearance
from ui.appearance_theme import AppearanceTheme
from ui.settings_theme_spec import SettingsThemeSpec


@dataclass(frozen=True, slots=True, eq=False)
class ShippedTheme:
    theme_id: str
    name: str
    document: AppearanceTheme
    theme: SettingsThemeSpec
    source_path: Path


def shipped_themes(themes_dir: Path) -> list[ShippedTheme]:
    """Every readable document of ``themes_dir``, by name."""
    entries = build_appearance_catalog(AppearanceFolders(Path(themes_dir))).entries
    return sorted((ShippedTheme(entry.theme_id, entry.name, entry.theme, project_appearance(entry.theme)[0],
                                entry.source_path) for entry in entries if entry.source_path is not None),
                  key=lambda theme: theme.name.casefold())
