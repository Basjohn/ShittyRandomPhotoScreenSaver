"""The reader of the older Widget theme files (``.srwtheme``), as ``ui/settings_theme_io.py`` is of the Settings ones.

SRPSS writes and ships none since 24 Dec 2026. The reader needs the whole core card and context role set and refuses an
unknown or mistyped role whole; the specialised roles of schema v3 are sparse, and an omitted one inherits when it is
drawn (``ui.widget_visual_roles``). What a theme may hold is decided in one place, the Appearance Theme's Widget scope
(``ui/appearance_theme.py``): this module reads the older file into that scope and draws its projection.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ui.appearance_projection import project_widget_scope
from ui.appearance_theme import (
    ThemeFileError as WidgetThemeFileError, WidgetScope, colors_from_payload, decode_theme_json, expect_exact_keys,
    expect_int, expect_mapping, expect_text, theme_files_in,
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
    "widget_theme_from_json",
    "widget_theme_from_payload",
]
