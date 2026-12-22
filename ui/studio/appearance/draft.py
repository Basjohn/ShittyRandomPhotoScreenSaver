"""The Theme Studio's draft: one authored theme document as editable values, and back. Qt-free.

The draft is the **authored** document, never a resolved one: a role the theme leaves out is ``None`` here and inherits,
whatever it resolves to. A user's own Style Override is not in it at all.

Values are flat, one key a role, in the plain form the edit session (``ui.studio.session``) compares and keeps:

* ``theme_id`` - which document the draft is of
* ``name``
* ``settings.backdrop`` - ``{"mode", "tint"}``
* ``settings.colors.<role>``, ``widgets.colors.<role>`` - ``[r, g, b, a]``
* ``settings.shadows.<role>`` - ``{"blur_radius", "offset_x", "offset_y", "color", "disabled_alpha_scale"}``
* ``settings.gradients.<role>`` - ``[[position, [r, g, b, a]], ...]``
* ``settings.roles.<role>``, ``widgets.roles.<role>`` - a number, a flag, a word or four radii

Every edit is admitted by the same types a theme file is (``ui.appearance_theme``), so a draft can always be saved.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from ui.appearance_roles import CORNERS, SETTINGS_ROLES, WIDGET_ROLES, admit_role_value
from ui.appearance_theme import AppearanceTheme, SettingsScope, WidgetScope, expect_text
from ui.settings_theme_spec import (
    DEFAULT_DARK_SETTINGS_THEME, TINTED_BACKDROP_MODES, GradientStop, GradientStyle, NativeBackdropStyle, Rgba, ShadowStyle,
)
from ui.widget_theme_spec import WIDGET_THEME_CORE_COLOR_ROLES
from ui.widget_visual_roles import WIDGET_THEME_OPTIONAL_COLOR_ROLES

ID: Final = "theme_id"
NAME: Final = "name"
BACKDROP: Final = "settings.backdrop"
#: The kinds of value a key holds, by its first two words (``theme_id``, ``name`` and ``settings.backdrop`` are their own).
COLOURS: Final = ("settings.colors", "widgets.colors")
SHADOWS: Final = "settings.shadows"
GRADIENTS: Final = "settings.gradients"
ROLES: Final = {"settings.roles": SETTINGS_ROLES, "widgets.roles": WIDGET_ROLES}
_SHADOW_NUMBERS: Final = ("blur_radius", "offset_x", "offset_y", "disabled_alpha_scale")


def split_key(key: str) -> tuple[str, str]:
    """``widgets.colors.card.fill`` -> (``widgets.colors``, ``card.fill``); a key without a role is its own kind."""
    if key in (ID, NAME, BACKDROP):
        return key, ""
    scope, kind, role = key.split(".", 2)
    return f"{scope}.{kind}", role


def _all_keys() -> frozenset[str]:
    reference = DEFAULT_DARK_SETTINGS_THEME
    names = {
        "settings.colors": reference.colors, SHADOWS: reference.shadows, GRADIENTS: reference.gradients,
        "widgets.colors": (*WIDGET_THEME_CORE_COLOR_ROLES, *WIDGET_THEME_OPTIONAL_COLOR_ROLES), **ROLES,
    }
    return frozenset((ID, NAME, BACKDROP, *(f"{kind}.{role}" for kind, roles in names.items() for role in roles)))


KEYS: Final[frozenset[str]] = _all_keys()
#: The keys a theme may leave out (``None``): everything else is always authored.
SPARSE: Final[frozenset[str]] = frozenset(
    key for key in KEYS
    if split_key(key)[0] in ROLES or (split_key(key)[0] == "widgets.colors"
                                      and split_key(key)[1] in WIDGET_THEME_OPTIONAL_COLOR_ROLES))


# one value -----------------------------------------------------------------------------------------------------------------

def _colour(value: Any) -> Rgba:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("a colour is red, green, blue and opacity")
    return Rgba(*value)


def _shadow(value: Mapping[str, Any]) -> ShadowStyle:
    return ShadowStyle(**{name: float(value[name]) for name in _SHADOW_NUMBERS}, color=_colour(value["color"]))


def _gradient(value: Any) -> GradientStyle:
    return GradientStyle(tuple(GradientStop(position, _colour(colour)) for position, colour in value))


def _backdrop(value: Mapping[str, Any]) -> NativeBackdropStyle:
    return NativeBackdropStyle(value["mode"], _colour(value["tint"]))


def _plain_shadow(style: ShadowStyle) -> dict[str, Any]:
    return {**{name: getattr(style, name) for name in _SHADOW_NUMBERS}, "color": style.color.as_list()}


def _plain_role(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def admit_value(key: str, value: Any) -> Any:
    """``value`` in the plain form ``key`` keeps, or an error that says what is wrong with it."""
    if key not in KEYS:
        raise KeyError(f"{key} is not part of a theme")
    if value is None:
        if key not in SPARSE:
            raise ValueError("every theme says this one itself; there is nothing to inherit from")
        return None
    kind, role = split_key(key)
    if key in (ID, NAME):
        return expect_text(value, key)
    if key == BACKDROP:
        style = _backdrop(value)
        return {"mode": style.mode, "tint": style.tint.as_list()}
    if kind in COLOURS:
        return _colour(value).as_list()
    if kind == SHADOWS:
        return _plain_shadow(_shadow(value))
    if kind == GRADIENTS:
        return [[stop.position, stop.color.as_list()] for stop in _gradient(value).stops]
    return _plain_role(admit_role_value(ROLES[kind][role], value))


# the whole document ----------------------------------------------------------------------------------------------------------

def draft_values(theme: AppearanceTheme) -> dict[str, Any]:
    """``theme`` as one value a key; what it does not say is ``None``."""
    settings, widgets = theme.settings, theme.widgets
    values: dict[str, Any] = dict.fromkeys(KEYS)
    values[ID], values[NAME] = theme.theme_id, theme.name
    values[BACKDROP] = {"mode": settings.backdrop.mode, "tint": settings.backdrop.tint.as_list()}
    for kind, colours in (("settings.colors", settings.colors), ("widgets.colors", widgets.colors)):
        values.update((f"{kind}.{role}", colour.as_list()) for role, colour in colours.items())
    values.update((f"{SHADOWS}.{role}", _plain_shadow(style)) for role, style in settings.shadows.items())
    values.update((f"{GRADIENTS}.{role}", [[stop.position, stop.color.as_list()] for stop in style.stops])
                  for role, style in settings.gradients.items())
    for kind, roles in (("settings.roles", settings.roles), ("widgets.roles", widgets.roles)):
        values.update((f"{kind}.{role}", _plain_role(value)) for role, value in roles.items())
    return values


def draft_theme(values: Mapping[str, Any]) -> AppearanceTheme:
    """The document ``values`` say, admitted whole as a theme file is."""
    parts: dict[str, dict[str, Any]] = {kind: {} for kind in (*COLOURS, SHADOWS, GRADIENTS, *ROLES)}
    for key, value in values.items():
        if value is None or key in (ID, NAME, BACKDROP):
            continue
        kind, role = split_key(key)
        if kind in COLOURS:
            value = Rgba(*value)
        elif kind == SHADOWS:
            value = _shadow(value)
        elif kind == GRADIENTS:
            value = _gradient(value)
        elif ROLES[kind][role].kind == CORNERS:
            value = tuple(value)
        parts[kind][role] = value
    return AppearanceTheme(
        theme_id=values[ID], name=values[NAME],
        settings=SettingsScope(backdrop=_backdrop(values[BACKDROP]), colors=parts["settings.colors"],
                               shadows=parts[SHADOWS], gradients=parts[GRADIENTS], roles=parts["settings.roles"]),
        widgets=WidgetScope(colors=parts["widgets.colors"], roles=parts["widgets.roles"]))


# what the edit session needs ----------------------------------------------------------------------------------------------------

class DraftFields:
    """The edit session's schema: every key of a theme, each admitted as a theme file admits it."""

    keys = KEYS

    @staticmethod
    def admit(key: str, candidate: Any, current: Any) -> Any:
        if key == BACKDROP and candidate["mode"] in TINTED_BACKDROP_MODES and candidate["tint"][3] == 0:
            # A tinted material must keep some tint. Turned on over a tint nobody could see, it starts at a density that
            # shows it; the opacity slider of one that is on stops just above nothing.
            alpha = 1 if current["mode"] in TINTED_BACKDROP_MODES else 160
            candidate = {**candidate, "tint": [*candidate["tint"][:3], alpha]}
        return admit_value(key, candidate)

    @staticmethod
    def unavailable(_path) -> bool:
        return False


class DraftStore:
    """The edit session's store: the draft itself, in memory. Nothing is written until the user saves."""

    def __init__(self, theme: AppearanceTheme) -> None:
        self._values = draft_values(theme)

    def snapshot(self) -> dict[str, Any]:
        return dict(self._values)

    def commit(self, values: Mapping[str, Any], _changed: frozenset[str]) -> dict[str, Any]:
        self._values = dict(values)
        return dict(values)

    def preset_label(self) -> str:
        return str(self._values[NAME])


__all__ = ["BACKDROP", "COLOURS", "DraftFields", "DraftStore", "GRADIENTS", "ID", "KEYS", "NAME", "ROLES", "SHADOWS", "SPARSE",
           "admit_value", "draft_theme", "draft_values", "split_key"]
