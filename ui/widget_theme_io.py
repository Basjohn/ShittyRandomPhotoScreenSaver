"""Strict file I/O for semantic runtime Widget Themes (``.srwtheme``).

Mirrors ``ui/settings_theme_io.py``: a ``.srwtheme`` file is an optional
serialized override, never required for the runtime to render. The compiled
``DEFAULT_DARK_WIDGET_THEME`` is the unconditional safe fallback. The strict
loader requires the complete core card/context role set and rejects unknown/mistyped
roles whole. Schema-v3 specialized semantic roles are intentionally sparse: omitted
optional roles inherit at runtime through ``ui.widget_visual_roles`` rather than being
partially merged here. What a theme may hold is decided in one place, the Appearance
Theme's Widget scope (``ui/appearance_theme.py``): this module reads the older file into
that scope and draws its projection.

Automatic user ``Custom`` state is **not** a file — it lives in normal SRPSS
Settings persistence. A real ``.srwtheme`` is produced only by explicit
export/authoring, which is what :func:`save_widget_theme_file` serves.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ui.appearance_projection import project_widget_scope, widget_scope_of
from ui.appearance_theme import (
    ThemeFileError as WidgetThemeFileError, WidgetScope, colors_from_payload, decode_theme_json, expect_exact_keys,
    expect_int, expect_mapping, expect_text, theme_files_in, write_theme_text,
)
from ui.widget_theme_spec import (
    WIDGET_THEME_SCHEMA_VERSION,
    WidgetThemeSpec,
)


WIDGET_THEME_FILE_FORMAT = "srpss.widget-theme"
WIDGET_THEME_FILE_EXTENSION = ".srwtheme"

_TOP_LEVEL_KEYS = frozenset(
    {
        "format",
        "schema_version",
        "theme_id",
        "name",
        "linked_settings_theme_id",
        "colors",
    }
)
# Optional within schema v3: a theme written before 6 Nov 2026 simply names no material.
_OPTIONAL_TOP_LEVEL_KEYS = frozenset({"surface_material"})

# Load bridge (Docs/Architecture/Persisted_Input_Compatibility.md): colour roles the
# schema no longer declares. A theme file or stored Custom snapshot that still carries
# one loads and drops it silently; nothing writes it again. ``context.menu.arrow``
# retired 12 Nov 2026 when the Context Menu's submenu arrow took its label's ink;
# ``system_stats.metric.surface`` 22 Dec 2026: nothing drew it (the tile is a wash of the text colour).
# A retired role is never also declared (core or optional).
RETIRED_WIDGET_THEME_COLOR_ROLES = frozenset({"context.menu.arrow", "system_stats.metric.surface"})


def widget_theme_to_payload(theme: WidgetThemeSpec) -> dict[str, Any]:
    """Return the canonical JSON-compatible payload for one WidgetThemeSpec."""

    if not isinstance(theme, WidgetThemeSpec):
        raise TypeError("theme must be a WidgetThemeSpec")
    roles = set(widget_scope_of(theme).roles) - {"card.material"}
    if roles:
        raise WidgetThemeFileError(f"theme: a {WIDGET_THEME_FILE_EXTENSION} file cannot hold {sorted(roles)!r}; "
                                   "save it as an Appearance theme")
    payload: dict[str, Any] = {
        "format": WIDGET_THEME_FILE_FORMAT,
        "schema_version": theme.schema_version,
        "theme_id": theme.theme_id,
        "name": theme.name,
        "linked_settings_theme_id": theme.linked_settings_theme_id,
    }
    # Only a theme that names a material carries the key, so older themes round-trip
    # byte for byte.
    if theme.surface_material is not None:
        payload["surface_material"] = theme.surface_material
    payload["colors"] = {token: color.as_list() for token, color in theme.colors.items()}
    return payload


def widget_theme_to_json(theme: WidgetThemeSpec) -> str:
    """Serialize one WidgetThemeSpec deterministically in the canonical format."""

    return json.dumps(widget_theme_to_payload(theme), ensure_ascii=False, indent=2) + "\n"


def widget_theme_from_payload(payload: Any) -> WidgetThemeSpec:
    """Strictly validate a decoded ``.srwtheme`` payload (whole or reject)."""

    obj = expect_mapping(payload, "theme")
    if "schema_version" not in obj:
        raise WidgetThemeFileError("theme: missing ['schema_version']")
    schema_version = expect_int(obj["schema_version"], "theme.schema_version")
    if schema_version != WIDGET_THEME_SCHEMA_VERSION:
        raise WidgetThemeFileError(f"theme.schema_version: unsupported version {schema_version}; "
                                   f"expected {WIDGET_THEME_SCHEMA_VERSION}")
    expect_exact_keys(obj, _TOP_LEVEL_KEYS, "theme", _OPTIONAL_TOP_LEVEL_KEYS)
    if obj["format"] != WIDGET_THEME_FILE_FORMAT:
        raise WidgetThemeFileError(f"theme.format: expected {WIDGET_THEME_FILE_FORMAT!r}, got {obj['format']!r}")

    expect_text(obj["theme_id"], "theme.theme_id")
    name = expect_text(obj["name"], "theme.name")
    link = obj["linked_settings_theme_id"]
    if link is not None and (not isinstance(link, str) or not link.strip()):
        raise WidgetThemeFileError("theme.linked_settings_theme_id: must be a string or null")

    roles = {}
    surface_material = obj.get("surface_material")
    if surface_material is not None:
        from rendering.quick.widgets.surface_material import (
            SURFACE_MATERIALS,
            normalize_surface_material,
        )

        if not isinstance(surface_material, str) or normalize_surface_material(surface_material) is None:
            raise WidgetThemeFileError(
                f"theme.surface_material: must be one of {list(SURFACE_MATERIALS)!r} or absent")
        roles["card.material"] = normalize_surface_material(surface_material)

    raw_colors = expect_mapping(obj["colors"], "colors")
    colors = colors_from_payload(
        {role: value for role, value in raw_colors.items() if role not in RETIRED_WIDGET_THEME_COLOR_ROLES})
    # Core card/context roles remain whole-or-reject. Schema v3 retains the sparse
    # optional role vocabulary introduced for specialized Widget semantics.
    return project_widget_scope(WidgetScope(colors=colors, roles=roles), theme_id=obj["theme_id"], name=name, link=link)


def widget_theme_from_json(text: str) -> WidgetThemeSpec:
    """Strictly parse and validate canonical ``.srwtheme`` JSON text."""

    return widget_theme_from_payload(decode_theme_json(text, "Widget theme", strict=False))


def load_widget_theme_file(path: str | os.PathLike[str]) -> WidgetThemeSpec:
    """Strictly load one complete Widget theme or raise on any failure."""

    return widget_theme_from_json(Path(path).read_text(encoding="utf-8"))


def save_widget_theme_file(theme: WidgetThemeSpec, path: str | os.PathLike[str]) -> Path:
    """Atomically write one complete canonical ``.srwtheme`` file."""

    return write_theme_text(path, widget_theme_to_json(theme), WIDGET_THEME_FILE_EXTENSION)


def discover_widget_theme_files(directory: str | os.PathLike[str]) -> tuple[Path, ...]:
    """Return deterministic ``.srwtheme`` candidates without loading them."""

    return theme_files_in(directory, WIDGET_THEME_FILE_EXTENSION)


__all__ = [
    "RETIRED_WIDGET_THEME_COLOR_ROLES",
    "WIDGET_THEME_FILE_EXTENSION",
    "WIDGET_THEME_FILE_FORMAT",
    "WidgetThemeFileError",
    "discover_widget_theme_files",
    "load_widget_theme_file",
    "save_widget_theme_file",
    "widget_theme_from_json",
    "widget_theme_from_payload",
    "widget_theme_to_json",
    "widget_theme_to_payload",
]
