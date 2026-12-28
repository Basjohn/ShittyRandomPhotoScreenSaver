"""Every appearance role that is not a colour: its kind, bounds, parent and default, declared once.

The Appearance Theme (``ui/appearance_theme.py``) may author any role here; whatever it leaves out resolves to the
nearest authored parent, then to the asked role's own default. A default is what the product draws without a theme
saying otherwise, so an element that differs from its role (the Media card's rounder corners) carries its own, and a role
that a light theme needs otherwise (``card.opacity``) has a second one for it.

A role exists only if a renderer draws it (``Docs/Architecture/Settings_Theme_Architecture.md``). Colour roles are
declared by ``ui/widget_visual_roles.py`` and the two compiled Default Dark maps. Qt-free.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from core.settings.default_contract import (
    CARD_BORDER_WIDTH_KEY, CARD_BORDER_WIDTH_MAX_PX, CARD_BORDER_WIDTH_MIN_PX, require_canonical_default,
)
from core.settings.surface_opacity import WIDGET_OPACITY_BASE, WIDGET_OPACITY_BASE_LIGHT

MATERIAL, BIAS, LENGTH, CORNERS = "material", "bias", "length", "corners"
FRACTION, FLAG, TONE = "fraction", "flag", "tone"

INHERIT_MATERIAL = "inherit"
TONES = ("auto", "light", "dark")
CORNER_MAX_PX = 48.0

#: The ordinary cards a theme can address on their own (``<card>.card.corners``): one name per family.
CARD_FAMILIES = ("clock", "weather", "media", "reddit", "gmail", "feeds", "steam", "system_stats", "system_audio_osd")
_FAMILY_OF_WIDGET = {
    "clock2": "clock", "clock3": "clock", "reddit2": "reddit", "steam_progress": "steam", "achievement_pulse": "steam",
    "abandonment_issues": "steam", "friend_pulse": "steam",
}


@dataclass(frozen=True, slots=True)
class AppearanceRole:
    name: str
    kind: str
    default: Any
    parent: str | None = None
    low: float = 0.0
    high: float = 0.0
    light_default: Any = None       # in a light theme (``ui.theme_semantics.is_light``), where it is another

    def default_in(self, light: bool) -> Any:
        return self.default if self.light_default is None or not light else self.light_default


def card_family(widget_id: str) -> str:
    """The theme's card name for a widget id (``friend_pulse`` is a ``steam`` card)."""
    identity = str(widget_id)
    if identity.startswith("feeds_"):
        return "feeds"
    return _FAMILY_OF_WIDGET.get(identity, identity)


def card_role(widget_id: str, part: str) -> str:
    """The role that says ``part`` (``corners``, ``border.width``, ``guard``) for a widget's card."""
    family = card_family(widget_id)
    return f"{family}.card.{part}" if family in CARD_FAMILIES else f"card.{part}"


def _corners(px: float) -> tuple[float, float, float, float]:
    return (px, px, px, px)


def _widget_roles() -> dict[str, AppearanceRole]:
    border = float(require_canonical_default(CARD_BORDER_WIDTH_KEY))
    border_low, border_high = float(CARD_BORDER_WIDTH_MIN_PX), float(CARD_BORDER_WIDTH_MAX_PX)
    roles = [
        AppearanceRole("card.material", MATERIAL, "normal"),
        # Inherit: the card's own drawn material, the user's per-widget choice included.
        AppearanceRole("card.border.material", MATERIAL, INHERIT_MATERIAL),
        AppearanceRole("header.material", MATERIAL, INHERIT_MATERIAL),
        AppearanceRole("media.transport.material", MATERIAL, INHERIT_MATERIAL),
        AppearanceRole("card.opacity", BIAS, WIDGET_OPACITY_BASE, low=-1.0, high=1.0,
                       light_default=WIDGET_OPACITY_BASE_LIGHT),
        AppearanceRole("card.border.opacity", BIAS, 0.0, low=-1.0, high=1.0),
        AppearanceRole("header.opacity", BIAS, 0.0, low=-1.0, high=1.0),
        AppearanceRole("media.transport.opacity", BIAS, 0.0, low=-1.0, high=1.0),
        AppearanceRole("card.border.width", LENGTH, border, low=border_low, high=border_high),
        AppearanceRole("card.corners", CORNERS, _corners(8.0), high=CORNER_MAX_PX),
        AppearanceRole("media.volume.outline.width", LENGTH,
                       float(require_canonical_default("widgets.media.spotify_volume_border_width_px")), high=8.0),
        AppearanceRole("card.guard", FLAG, True),
        AppearanceRole("header.guard", FLAG, True, "card.guard"),
        AppearanceRole("context.menu.guard", FLAG, True, "card.guard"),
        # No parent: switching the cards' guard never brings these two back.
        AppearanceRole("media.transport.guard", FLAG, False),
        AppearanceRole("media.volume.guard", FLAG, False),
        AppearanceRole("border.shown", FLAG, True),
        AppearanceRole("overlay.control.opacity", FRACTION, 0.6, low=0.0, high=1.0),
        AppearanceRole("text.tone", TONE, "auto"),
    ]
    own_corners = {"steam": 10.0, "clock": 12.0, "system_stats": 12.0, "system_audio_osd": 12.0, "media": 18.0}
    for family in CARD_FAMILIES:
        roles += [
            AppearanceRole(f"{family}.card.corners", CORNERS, _corners(own_corners.get(family, 8.0)), "card.corners",
                           high=CORNER_MAX_PX),
            AppearanceRole(f"{family}.card.border.width", LENGTH, border, "card.border.width",
                           low=border_low, high=border_high),
        ]
        if family != "system_audio_osd":        # the Volume OSD's card takes no material, so it has no guard to draw
            roles.append(AppearanceRole(f"{family}.card.guard", FLAG, True, "card.guard"))
    return {role.name: role for role in roles}


WIDGET_ROLES: Mapping[str, AppearanceRole] = MappingProxyType(_widget_roles())
SETTINGS_ROLES: Mapping[str, AppearanceRole] = MappingProxyType({role.name: role for role in (
    AppearanceRole("window.opacity", BIAS, 0.0, low=-1.0, high=1.0),
    AppearanceRole("border.shown", FLAG, True),
    AppearanceRole("text.tone", TONE, "auto"),
    # How much of the backing that keeps small words readable over a bright desktop the panels take: 0 is none.
    AppearanceRole("panel.backing", FRACTION, 1.0, low=0.0, high=1.0),
    # How strong the tight shadow around words on the clear glass itself is; 0: their own cast shadow in its place.
    AppearanceRole("text.ring", FRACTION, 1.0, low=0.0, high=1.0),
)})


def _number(value: Any, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("must be a number")
    if value != value:
        raise ValueError("NaN is not a value a theme can hold")
    if not low <= value <= high:                       # compared as it came: a huge integer has no float
        raise ValueError(f"must be from {low:g} to {high:g}")
    return float(value)


def admit_role_value(role: AppearanceRole, value: Any) -> Any:
    """``value`` in the role's one canonical form, or an error saying what the role takes. Never clamps."""
    if role.kind in (BIAS, LENGTH, FRACTION):
        return _number(value, role.low, role.high)
    if role.kind == FLAG:
        if not isinstance(value, bool):
            raise TypeError("must be true or false")
        return value
    if role.kind == TONE:
        if value not in TONES:
            raise ValueError(f"must be one of {list(TONES)!r}")
        return str(value)
    if role.kind == CORNERS:
        if isinstance(value, (list, tuple)):
            if len(value) != 4:
                raise ValueError("must be one radius or four (top left, top right, bottom right, bottom left)")
            return tuple(_number(radius, role.low, role.high) for radius in value)
        return _corners(_number(value, role.low, role.high))
    from rendering.quick.widgets.surface_material import SURFACE_MATERIALS

    allowed = (*SURFACE_MATERIALS, INHERIT_MATERIAL) if role.default == INHERIT_MATERIAL else SURFACE_MATERIALS
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"must be one of {list(allowed)!r}")
    return value


def admit_roles(table: Mapping[str, AppearanceRole], authored: Mapping[str, Any]) -> dict[str, Any]:
    """Authored role values, each checked; the first unknown role or impossible value refuses them all."""
    admitted = {}
    for name, value in authored.items():
        role = table.get(name)
        if role is None:
            raise ValueError(f"{name}: is not a role this scope draws")
        try:
            admitted[name] = admit_role_value(role, value)
        except (TypeError, ValueError) as exc:
            raise type(exc)(f"{name}: {exc}") from exc
    return admitted


def resolve_roles(table: Mapping[str, AppearanceRole], authored: Mapping[str, Any], *,
                  light: bool = False) -> dict[str, Any]:
    """Every role of ``table`` as one flat value: the nearest authored of itself and its parents, else its default."""
    flat = {}
    for name, role in table.items():
        source: AppearanceRole | None = role
        while source is not None and source.name not in authored:
            source = table[source.parent] if source.parent else None
        flat[name] = role.default_in(light) if source is None else authored[source.name]
    return flat


def least_authored(table: Mapping[str, AppearanceRole], authored: Mapping[str, Any], *,
                   light: bool = False) -> dict[str, Any]:
    """``authored`` without the values whose removal changes nothing any role resolves to."""
    wanted = resolve_roles(table, authored, light=light)
    kept = dict(authored)
    for name in tuple(kept):
        trial = {key: value for key, value in kept.items() if key != name}
        if resolve_roles(table, trial, light=light) == wanted:
            kept = trial
    return kept


DEFAULT_WIDGET_VALUES: Mapping[str, Any] = MappingProxyType(resolve_roles(WIDGET_ROLES, {}))
LIGHT_WIDGET_VALUES: Mapping[str, Any] = MappingProxyType(resolve_roles(WIDGET_ROLES, {}, light=True))
DEFAULT_SETTINGS_VALUES: Mapping[str, Any] = MappingProxyType(resolve_roles(SETTINGS_ROLES, {}))


__all__ = [
    "AppearanceRole", "BIAS", "CARD_FAMILIES", "CORNERS", "CORNER_MAX_PX", "DEFAULT_SETTINGS_VALUES",
    "DEFAULT_WIDGET_VALUES", "FLAG", "FRACTION", "INHERIT_MATERIAL", "LENGTH", "LIGHT_WIDGET_VALUES", "MATERIAL",
    "SETTINGS_ROLES", "TONE", "TONES", "WIDGET_ROLES", "admit_role_value", "admit_roles", "card_family", "card_role", "least_authored", "resolve_roles",
]
