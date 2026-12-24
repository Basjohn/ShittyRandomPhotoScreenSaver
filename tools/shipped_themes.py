"""The shipped Appearance Themes as the capture tools want them: each document with the Settings projection it draws."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ui.appearance_catalog import AppearanceFolders, build_appearance_catalog, plain_name
from ui.appearance_projection import project_appearance
from ui.appearance_theme import AppearanceTheme, load_appearance_file
from ui.settings_theme_spec import SettingsThemeSpec, strip_material_tag

THEMES = Path(__file__).resolve().parents[1] / "themes"


@dataclass(frozen=True, slots=True, eq=False)
class ShippedTheme:
    theme_id: str
    name: str
    document: AppearanceTheme
    theme: SettingsThemeSpec
    source_path: Path | None


def shipped_themes(themes_dir: Path, *, builtin: bool = False) -> list[ShippedTheme]:
    """Every readable document of ``themes_dir``, by name; with ``builtin`` the compiled theme, which has no file, too."""
    entries = build_appearance_catalog(AppearanceFolders(Path(themes_dir))).entries
    return sorted((ShippedTheme(entry.theme_id, entry.name, entry.theme, project_appearance(entry.theme)[0],
                                entry.source_path) for entry in entries if builtin or entry.source_path is not None),
                  key=lambda theme: theme.name.casefold())


def load_window_theme(path: str | Path) -> SettingsThemeSpec:
    """The Settings projection of one document file."""
    return project_appearance(load_appearance_file(path))[0]


def theme_document(which: str | Path, themes_dir: Path = THEMES) -> AppearanceTheme:
    """The document a tool's ``--theme`` means: a file, or a shipped theme by its name, with or without its tags."""
    if Path(which).is_file():
        return load_appearance_file(which)
    wanted = str(which).casefold()
    for theme in shipped_themes(themes_dir, builtin=True):
        if wanted in {name.casefold() for name in (theme.name, strip_material_tag(theme.name), plain_name(theme.name),
                                                   theme.theme_id)}:
            return theme.document
    raise ValueError(f"no theme is called {str(which)!r} in {themes_dir}")
