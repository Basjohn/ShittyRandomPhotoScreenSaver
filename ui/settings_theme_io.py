"""The reader of the older Settings theme files (``.srtheme``).

SRPSS writes and ships none since 24 Dec 2026; an updated installation and a user's own folder still hold them, and the
conversion to Appearance Themes reads them (``ui/appearance_conversion.py``). The reader is strict: it refuses an
incomplete or mistyped set of roles whole.

What a theme may hold is decided in one place, the Appearance Theme's Settings scope (``ui/appearance_theme.py``):
this module reads the older file into that scope and draws its projection.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ui.appearance_projection import project_settings_scope
from ui.appearance_theme import (
    ThemeFileError as SettingsThemeFileError, decode_theme_json, expect_exact_keys, expect_int, expect_mapping,
    expect_text, settings_scope_from_payload, theme_files_in,
)
from ui.settings_theme_input_compat import (
    LegacySettingsThemeInputError,
    promote_legacy_settings_theme_payload,
)
from ui.settings_theme_spec import (
    SETTINGS_THEME_SCHEMA_VERSION,
    SettingsThemeSpec,
)


SETTINGS_THEME_FILE_FORMAT = "srpss.settings-theme"
SETTINGS_THEME_FILE_EXTENSION = ".srtheme"


_TOP_LEVEL_KEYS = frozenset(
    {
        "format",
        "schema_version",
        "name",
        "backdrop",
        "colors",
        "shadows",
        "gradients",
    }
)


def settings_theme_from_payload(payload: Any) -> SettingsThemeSpec:
    """Strictly validate a decoded ``.srtheme`` payload."""

    obj = expect_mapping(payload, "theme")
    expect_exact_keys(obj, _TOP_LEVEL_KEYS, "theme")
    if obj["format"] != SETTINGS_THEME_FILE_FORMAT:
        raise SettingsThemeFileError(
            f"theme.format: expected {SETTINGS_THEME_FILE_FORMAT!r}, got {obj['format']!r}")

    try:
        obj, _ = promote_legacy_settings_theme_payload(obj)
    except LegacySettingsThemeInputError as exc:
        raise SettingsThemeFileError(f"theme: {exc}") from exc

    schema_version = expect_int(obj["schema_version"], "theme.schema_version")
    if schema_version != SETTINGS_THEME_SCHEMA_VERSION:
        raise SettingsThemeFileError(f"theme.schema_version: unsupported version {schema_version}; "
                                     f"expected {SETTINGS_THEME_SCHEMA_VERSION}")
    expect_text(obj["name"], "theme.name")

    # A typo or omitted role is a whole-theme validation failure. Historical
    # schema promotion has already happened at the explicit input boundary.
    return project_settings_scope(settings_scope_from_payload(obj), name=obj["name"])


def settings_theme_from_json(text: str) -> SettingsThemeSpec:
    """Strictly parse and validate canonical ``.srtheme`` JSON text."""

    return settings_theme_from_payload(decode_theme_json(text, "Settings theme", strict=False))


def load_settings_theme_file(path: str | os.PathLike[str]) -> SettingsThemeSpec:
    """Strictly load one complete theme or raise on any failure."""

    source = Path(path)
    text = source.read_text(encoding="utf-8")
    return settings_theme_from_json(text)


def discover_settings_theme_files(directory: str | os.PathLike[str]) -> tuple[Path, ...]:
    """Return deterministic ``.srtheme`` candidates without loading them."""

    return theme_files_in(directory, SETTINGS_THEME_FILE_EXTENSION)


__all__ = [
    "SETTINGS_THEME_FILE_EXTENSION",
    "SETTINGS_THEME_FILE_FORMAT",
    "SettingsThemeFileError",
    "discover_settings_theme_files",
    "load_settings_theme_file",
    "settings_theme_from_json",
    "settings_theme_from_payload",
]
