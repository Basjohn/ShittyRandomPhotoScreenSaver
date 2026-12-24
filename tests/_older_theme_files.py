"""The older theme files, written: nothing in SRPSS writes a ``.srtheme`` or a ``.srwtheme`` file any more, it only reads
them, so a test that needs one makes it here."""
from __future__ import annotations

import json
from pathlib import Path

from ui.appearance_theme import settings_scope_to_payload
from ui.settings_theme_io import SETTINGS_THEME_FILE_FORMAT
from ui.widget_theme_io import WIDGET_THEME_FILE_FORMAT


def settings_theme_to_payload(theme) -> dict:
    return {"format": SETTINGS_THEME_FILE_FORMAT, "schema_version": theme.schema_version, "name": theme.name,
            **settings_scope_to_payload(theme)}


def widget_theme_to_payload(theme) -> dict:
    """``surface_material`` only where the theme names one, as the files had it."""
    return {"format": WIDGET_THEME_FILE_FORMAT, "schema_version": theme.schema_version, "theme_id": theme.theme_id,
            "name": theme.name, "linked_settings_theme_id": theme.linked_settings_theme_id,
            **({} if theme.surface_material is None else {"surface_material": theme.surface_material}),
            "colors": {role: color.as_list() for role, color in theme.colors.items()}}


def _save(payload: dict, path: Path) -> Path:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return Path(path)


def save_settings_theme_file(theme, path: Path) -> Path:
    return _save(settings_theme_to_payload(theme), path)


def save_widget_theme_file(theme, path: Path) -> Path:
    return _save(widget_theme_to_payload(theme), path)
