"""The surfaces a card can have: their ids, their names, and what a stored value means (Docs/Architecture/
Card_Surface_Materials.md). What a card then wears is ``rendering/quick/widgets/surface_material.py``'s. Free of Qt."""
from __future__ import annotations

NORMAL = "normal"
INHERIT = "inherit"
# The Style Overrides baseline's default: the active Widget Theme's material.
THEME = "theme"
# Canonical order: the Settings combo lists them so; Normal is the default.
SURFACE_MATERIALS: tuple[str, ...] = ("normal", "acrylic", "glass", "frosted", "mica", "smoked")
SURFACE_MATERIAL_LABELS: dict[str, str] = {
    "theme": "Theme",
    "normal": "Normal",
    "acrylic": "Acrylic",
    "glass": "Glass",
    "frosted": "Frosted",
    "mica": "Mica",
    "smoked": "Smoked",
}


def normalize_surface_material(value: object, *, allow_inherit: bool = False,
                               allow_theme: bool = False) -> str | None:
    """The canonical material id for ``value`` (case-insensitive), or None if unknown."""

    text = str(value or "").strip().lower()
    if allow_inherit and text == INHERIT:
        return INHERIT
    if allow_theme and text == THEME:
        return THEME
    return text if text in SURFACE_MATERIALS else None


def card_surface_material(value: object) -> str:
    """One card's stored choice: a material, or Inherit where it names none."""
    return normalize_surface_material(value, allow_inherit=True) or INHERIT


def child_surface_material(value: object) -> str:
    """The same of a part that has a surface of its own; Normal was called flat there once."""
    return NORMAL if str(value).strip().lower() == "flat" else card_surface_material(value)


__all__ = ["INHERIT", "NORMAL", "SURFACE_MATERIALS", "SURFACE_MATERIAL_LABELS", "THEME", "card_surface_material",
           "child_surface_material",            "normalize_surface_material"]
