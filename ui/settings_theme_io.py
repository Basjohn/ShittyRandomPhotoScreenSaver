"""Strict file I/O for semantic Settings GUI themes.

A ``.srtheme`` file is an optional serialized override. It is never required
for Settings to render: :data:`DEFAULT_DARK_SETTINGS_THEME` remains compiled
into Python and is the unconditional safe fallback.

The strict loader rejects incomplete or mistyped semantic role sets rather
than silently merging them. The safe loader converts every file/read/parse/
schema/validation failure into the built-in Default Dark ThemeSpec plus an
error string suitable for a future Themes UI.

What a theme may hold is decided in one place, the Appearance Theme's Settings scope (``ui/appearance_theme.py``):
this module reads the older file into that scope and draws its projection.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from ui.appearance_projection import project_settings_scope, settings_scope_of
from ui.appearance_theme import (
    ThemeFileError as SettingsThemeFileError, decode_theme_json, expect_exact_keys, expect_int, expect_mapping,
    expect_text, settings_scope_from_payload, settings_scope_to_payload,
)
from ui.settings_theme_input_compat import (
    LegacySettingsThemeInputError,
    promote_legacy_settings_theme_payload,
)
from ui.settings_theme_spec import (
    DEFAULT_DARK_SETTINGS_THEME,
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


@dataclass(frozen=True, slots=True)
class SettingsThemeLoadResult:
    """Outcome returned by the non-throwing safe loader."""

    theme: SettingsThemeSpec
    source_path: Path | None
    loaded_from_file: bool
    error: str | None = None

    @property
    def used_fallback(self) -> bool:
        return not self.loaded_from_file


def settings_theme_to_payload(theme: SettingsThemeSpec) -> dict[str, Any]:
    """Return the canonical JSON-compatible payload for one resolved ThemeSpec."""

    if not isinstance(theme, SettingsThemeSpec):
        raise TypeError("theme must be a SettingsThemeSpec")
    roles = settings_scope_of(theme).roles
    if roles:
        raise SettingsThemeFileError(f"theme: a {SETTINGS_THEME_FILE_EXTENSION} file cannot hold {sorted(roles)!r}; "
                                     "save it as an Appearance theme")

    return {
        "format": SETTINGS_THEME_FILE_FORMAT,
        "schema_version": theme.schema_version,
        "name": theme.name,
        **settings_scope_to_payload(theme),
    }


def settings_theme_to_json(theme: SettingsThemeSpec) -> str:
    """Serialize one ThemeSpec deterministically in the canonical file format."""

    return (
        json.dumps(
            settings_theme_to_payload(theme),
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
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


def load_settings_theme_or_default(
    path: str | os.PathLike[str] | None,
) -> SettingsThemeLoadResult:
    """Load one theme without ever returning an invalid Settings theme.

    ``None`` means no file-backed override was requested. Any file/read/parse/
    schema/semantic validation failure returns the compiled-in Default Dark
    ThemeSpec instead.
    """

    if path is None:
        return SettingsThemeLoadResult(
            theme=DEFAULT_DARK_SETTINGS_THEME,
            source_path=None,
            loaded_from_file=False,
            error=None,
        )

    source = Path(path)
    try:
        theme = load_settings_theme_file(source)
    except (OSError, SettingsThemeFileError, TypeError, ValueError) as exc:
        return SettingsThemeLoadResult(
            theme=DEFAULT_DARK_SETTINGS_THEME,
            source_path=source,
            loaded_from_file=False,
            error=str(exc),
        )

    return SettingsThemeLoadResult(
        theme=theme,
        source_path=source,
        loaded_from_file=True,
        error=None,
    )


def save_settings_theme_file(
    theme: SettingsThemeSpec,
    path: str | os.PathLike[str],
) -> Path:
    """Atomically write one complete canonical ``.srtheme`` file."""

    target = Path(path)
    if target.suffix.lower() != SETTINGS_THEME_FILE_EXTENSION:
        raise ValueError(
            f"Settings theme files must use {SETTINGS_THEME_FILE_EXTENSION}"
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    text = settings_theme_to_json(theme)

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    finally:
        if temp_path is not None and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass

    return target


def discover_settings_theme_files(
    directory: str | os.PathLike[str],
) -> tuple[Path, ...]:
    """Return deterministic ``.srtheme`` candidates without loading them."""

    root = Path(directory)
    if not root.is_dir():
        return ()
    return tuple(
        sorted(
            (
                path
                for path in root.iterdir()
                if path.is_file()
                and path.suffix.lower() == SETTINGS_THEME_FILE_EXTENSION
            ),
            key=lambda path: (path.name.casefold(), path.name),
        )
    )


__all__ = [
    "SETTINGS_THEME_FILE_EXTENSION",
    "SETTINGS_THEME_FILE_FORMAT",
    "SettingsThemeFileError",
    "SettingsThemeLoadResult",
    "discover_settings_theme_files",
    "load_settings_theme_file",
    "load_settings_theme_or_default",
    "save_settings_theme_file",
    "settings_theme_from_json",
    "settings_theme_from_payload",
    "settings_theme_to_json",
    "settings_theme_to_payload",
]
