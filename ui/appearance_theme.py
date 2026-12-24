"""The Appearance Theme: one typed, versioned document that says how Settings and the widgets look.

Two scopes that never read each other: ``settings`` (the native Settings window) and ``widgets`` (the retained Quick
scene). Each holds its semantic colours and its ``roles``, every authored value that is not a colour
(``ui/appearance_roles.py``). ``ui/appearance_projection.py`` turns a document into the two flat records the renderers
read. Design and precedence: ``Docs/Tasks/Design/M4_Appearance.md``.

A document is admitted whole or refused whole. The scopes check themselves when they are built, so a document made in
memory and one read from disk meet the same rules; the older ``.srtheme`` and ``.srwtheme`` readers build the same
scopes and so have no rules of their own. Qt-free.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any

from core.utils.atomic_files import atomic_write_bytes
from ui.appearance_roles import SETTINGS_ROLES, WIDGET_ROLES, admit_roles
from ui.settings_theme_spec import (
    DEFAULT_DARK_SETTINGS_THEME, GradientStop, GradientStyle, NativeBackdropStyle, Rgba, ShadowStyle,
)
from ui.widget_theme_spec import WIDGET_THEME_CORE_COLOR_ROLES
from ui.widget_visual_roles import WIDGET_THEME_OPTIONAL_COLOR_ROLES

APPEARANCE_FILE_FORMAT = "srpss.appearance-theme"
APPEARANCE_FILE_EXTENSION = ".srappearance"
APPEARANCE_SCHEMA_VERSION = 1


class ThemeFileError(ValueError):
    """A theme file or payload is readable but not a valid theme; the message starts with the path of the fault."""


# Scopes -------------------------------------------------------------------------------------------------------------

def _require_role_set(value: Mapping[str, Any], required, path: str, optional=frozenset()) -> None:
    actual = set(value)
    missing, unexpected = sorted(set(required) - actual), sorted(actual - set(required) - set(optional), key=str)
    details = [f"{label} {names!r}" for label, names in (("missing semantic roles", missing),
                                                         ("unknown semantic roles", unexpected)) if names]
    if details:
        raise ThemeFileError(f"{path}: {'; '.join(details)}")


def _require_type(values: Mapping[str, Any], kind: type, path: str) -> None:
    for name, value in values.items():
        if not isinstance(value, kind):
            raise ThemeFileError(f"{path}.{name}: must be {kind.__name__}")


def _freeze_scope(scope, maps: tuple[str, ...], table, path: str) -> None:
    for name in maps:
        object.__setattr__(scope, name, MappingProxyType(dict(getattr(scope, name))))
    try:
        roles = admit_roles(table, scope.roles)
    except (TypeError, ValueError) as exc:
        raise ThemeFileError(f"{path}.{exc}") from exc
    object.__setattr__(scope, "roles", MappingProxyType(roles))


@dataclass(frozen=True, slots=True)
class SettingsScope:
    """What the native Settings window draws. Colours, shadows and gradients are complete; ``roles`` is sparse."""

    backdrop: NativeBackdropStyle
    colors: Mapping[str, Rgba]
    shadows: Mapping[str, ShadowStyle]
    gradients: Mapping[str, GradientStyle]
    roles: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.backdrop, NativeBackdropStyle):
            raise ThemeFileError("backdrop: must be a backdrop")
        reference = DEFAULT_DARK_SETTINGS_THEME
        for name, kind in (("colors", Rgba), ("shadows", ShadowStyle), ("gradients", GradientStyle)):
            _require_role_set(getattr(self, name), getattr(reference, name), name)
            _require_type(getattr(self, name), kind, name)
        _freeze_scope(self, ("colors", "shadows", "gradients"), SETTINGS_ROLES, "roles")


@dataclass(frozen=True, slots=True)
class WidgetScope:
    """What the Quick scene draws. The core colours are complete; optional colours and ``roles`` are sparse."""

    colors: Mapping[str, Rgba]
    roles: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_role_set(self.colors, WIDGET_THEME_CORE_COLOR_ROLES, "colors", WIDGET_THEME_OPTIONAL_COLOR_ROLES)
        _require_type(self.colors, Rgba, "colors")
        _freeze_scope(self, ("colors",), WIDGET_ROLES, "roles")


@dataclass(frozen=True, slots=True)
class AppearanceTheme:
    theme_id: str
    name: str
    settings: SettingsScope
    widgets: WidgetScope
    schema_version: int = APPEARANCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("theme_id", "name"):
            object.__setattr__(self, name, expect_text(getattr(self, name), name))
        if self.schema_version != APPEARANCE_SCHEMA_VERSION:
            raise ThemeFileError(f"schema_version: unsupported version {self.schema_version}; "
                                 f"expected {APPEARANCE_SCHEMA_VERSION}")
        if not isinstance(self.settings, SettingsScope) or not isinstance(self.widgets, WidgetScope):
            raise TypeError("an Appearance Theme needs one Settings scope and one Widget scope")


# Decoding: the shared primitives, each error naming its path ----------------------------------------------------------

def expect_mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ThemeFileError(f"{path}: must be an object")
    return value


def expect_exact_keys(value: Mapping[str, Any], expected, path: str, optional=frozenset()) -> None:
    actual = set(value)
    missing, unexpected = sorted(set(expected) - actual), sorted(actual - set(expected) - set(optional), key=str)
    details = [f"{label} {names!r}" for label, names in (("missing", missing), ("unexpected", unexpected)) if names]
    if details:
        raise ThemeFileError(f"{path}: {'; '.join(details)}")


def expect_text(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ThemeFileError(f"{path}: must be a non-empty string")
    return value.strip()


def expect_int(value: Any, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ThemeFileError(f"{path}: must be an integer")
    return value


def _expect_number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeFileError(f"{path}: must be numeric")
    try:
        return float(value)
    except OverflowError as exc:
        raise ThemeFileError(f"{path}: is too large a number") from exc


def _built(path: str, build):
    """``build()``, a bare constructor error becoming one that names ``path``."""
    try:
        return build()
    except ThemeFileError:
        raise
    except (TypeError, ValueError) as exc:
        raise ThemeFileError(f"{path}: {exc}") from exc


def rgba_from_payload(value: Any, path: str) -> Rgba:
    if not isinstance(value, list) or len(value) != 4:
        raise ThemeFileError(f"{path}: must be an [r, g, b, a] list")
    channels = [expect_int(channel, f"{path}[{index}]") for index, channel in enumerate(value)]
    return _built(path, lambda: Rgba(*channels))


def colors_from_payload(value: Any, path: str = "colors") -> dict[str, Rgba]:
    return {token: rgba_from_payload(color, f"{path}.{token}") for token, color in expect_mapping(value, path).items()}


def _backdrop_from_payload(value: Any) -> NativeBackdropStyle:
    obj = expect_mapping(value, "backdrop")
    expect_exact_keys(obj, {"mode", "tint"}, "backdrop")
    mode = expect_text(obj["mode"], "backdrop.mode")
    return _built("backdrop", lambda: NativeBackdropStyle(mode=mode, tint=rgba_from_payload(obj["tint"],
                                                                                           "backdrop.tint")))


_SHADOW_NUMBERS = ("blur_radius", "offset_x", "offset_y", "disabled_alpha_scale")


def _shadow_from_payload(value: Any, path: str) -> ShadowStyle:
    obj = expect_mapping(value, path)
    expect_exact_keys(obj, {*_SHADOW_NUMBERS, "color"}, path)
    numbers = {name: _expect_number(obj[name], f"{path}.{name}") for name in _SHADOW_NUMBERS}
    return _built(path, lambda: ShadowStyle(color=rgba_from_payload(obj["color"], f"{path}.color"), **numbers))


def _gradient_from_payload(value: Any, path: str) -> GradientStyle:
    obj = expect_mapping(value, path)
    expect_exact_keys(obj, {"stops"}, path)
    if not isinstance(obj["stops"], list):
        raise ThemeFileError(f"{path}.stops: must be a list")
    stops = []
    for index, raw in enumerate(obj["stops"]):
        at = f"{path}.stops[{index}]"
        stop = expect_mapping(raw, at)
        expect_exact_keys(stop, {"position", "color"}, at)
        position = _expect_number(stop["position"], f"{at}.position")
        color = rgba_from_payload(stop["color"], f"{at}.color")
        stops.append(_built(at, lambda: GradientStop(position=position, color=color)))
    return _built(path, lambda: GradientStyle(stops=tuple(stops)))


def settings_scope_from_payload(obj: Mapping[str, Any]) -> SettingsScope:
    """The Settings scope of a decoded object (its colours, shadows and gradients in their declared order)."""
    raw = {name: expect_mapping(obj[name], name) for name in ("colors", "shadows", "gradients")}
    decode = {"colors": rgba_from_payload, "shadows": _shadow_from_payload, "gradients": _gradient_from_payload}
    maps = {}
    for name, values in raw.items():
        declared = getattr(DEFAULT_DARK_SETTINGS_THEME, name)
        _require_role_set(values, declared, name)
        maps[name] = {token: decode[name](values[token], f"{name}.{token}") for token in declared}
    return SettingsScope(backdrop=_backdrop_from_payload(obj["backdrop"]),
                         roles=expect_mapping(obj.get("roles", {}), "roles"), **maps)


def settings_scope_to_payload(scope) -> dict[str, Any]:
    """The Settings part of a file, without ``roles`` (``scope``: a scope or its projection)."""
    return {
        "backdrop": {"mode": scope.backdrop.mode, "tint": scope.backdrop.tint.as_list()},
        "colors": {token: color.as_list() for token, color in scope.colors.items()},
        "shadows": {token: {"blur_radius": shadow.blur_radius, "offset_x": shadow.offset_x,
                            "offset_y": shadow.offset_y, "color": shadow.color.as_list(),
                            "disabled_alpha_scale": shadow.disabled_alpha_scale}
                    for token, shadow in scope.shadows.items()},
        "gradients": {token: {"stops": [{"position": stop.position, "color": stop.color.as_list()}
                                        for stop in gradient.stops]}
                      for token, gradient in scope.gradients.items()},
    }


def decode_theme_json(text: str, kind: str, *, strict: bool = True) -> Any:
    """Decoded JSON. ``strict`` refuses a repeated key (the first one would vanish); the older formats keep reading what
    they always read, so no file a user has stops loading. Which numbers a value may be, the scopes say: a shadow's blur
    and offsets have always taken an endless one, so a document made from an older file can hold it too."""
    if not isinstance(text, str):
        raise TypeError(f"{kind} JSON text must be a string")

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            repeated = sorted({key for key, _ in pairs if sum(key == other for other, _ in pairs) > 1})
            raise ThemeFileError(f"Invalid {kind} JSON: repeated keys {repeated!r}")
        return obj

    try:
        return json.loads(text, object_pairs_hook=unique if strict else None)
    except json.JSONDecodeError as exc:
        raise ThemeFileError(f"Invalid {kind} JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except RecursionError as exc:
        raise ThemeFileError(f"Invalid {kind} JSON: it is nested too deeply") from exc


# The document's own file ----------------------------------------------------------------------------------------------

def _scoped(name: str, build):
    try:
        return build()
    except ThemeFileError as exc:
        raise ThemeFileError(f"{name}.{exc}") from exc


def appearance_from_payload(payload: Any) -> AppearanceTheme:
    obj = expect_mapping(payload, "theme")
    if obj.get("format") != APPEARANCE_FILE_FORMAT:
        raise ThemeFileError(f"theme.format: expected {APPEARANCE_FILE_FORMAT!r}, got {obj.get('format')!r}")
    # The version is read before the shape: a newer file is refused for being newer, not for a key it added.
    version = expect_int(obj.get("schema_version"), "theme.schema_version")
    if version != APPEARANCE_SCHEMA_VERSION:
        raise ThemeFileError(f"theme.schema_version: unsupported version {version}; "
                             f"expected {APPEARANCE_SCHEMA_VERSION}")
    expect_exact_keys(obj, {"format", "schema_version", "theme_id", "name", "settings", "widgets"}, "theme")
    settings, widgets = expect_mapping(obj["settings"], "settings"), expect_mapping(obj["widgets"], "widgets")
    expect_exact_keys(settings, {"backdrop", "colors", "shadows", "gradients"}, "settings", {"roles"})
    expect_exact_keys(widgets, {"colors"}, "widgets", {"roles"})
    return AppearanceTheme(
        theme_id=expect_text(obj["theme_id"], "theme.theme_id"), name=expect_text(obj["name"], "theme.name"),
        settings=_scoped("settings", lambda: settings_scope_from_payload(settings)),
        widgets=_scoped("widgets", lambda: WidgetScope(colors=colors_from_payload(widgets["colors"]),
                                                       roles=expect_mapping(widgets.get("roles", {}), "roles"))))


def _roles_to_payload(roles: Mapping[str, Any]) -> dict[str, Any]:
    return {"roles": {name: list(value) if isinstance(value, tuple) else value for name, value in roles.items()}
            } if roles else {}


def appearance_to_payload(theme: AppearanceTheme) -> dict[str, Any]:
    return {
        "format": APPEARANCE_FILE_FORMAT, "schema_version": theme.schema_version,
        "theme_id": theme.theme_id, "name": theme.name,
        "settings": {**settings_scope_to_payload(theme.settings), **_roles_to_payload(theme.settings.roles)},
        "widgets": {"colors": {token: color.as_list() for token, color in theme.widgets.colors.items()},
                    **_roles_to_payload(theme.widgets.roles)},
    }


def appearance_from_json(text: str) -> AppearanceTheme:
    return appearance_from_payload(decode_theme_json(text, "Appearance theme"))


# A list of plain values, over several lines. No JSON string holds a raw newline, so text never matches.
_PLAIN_LIST_RE = re.compile(r"\[\n\s+([^\[\]{}]*?)\n\s+\]")


def appearance_to_json(theme: AppearanceTheme) -> str:
    """The document as its file holds it: one line a colour."""
    text = json.dumps(appearance_to_payload(theme), ensure_ascii=False, indent=2)
    return _PLAIN_LIST_RE.sub(lambda match: "[" + re.sub(r",\n\s+", ", ", match.group(1)) + "]", text) + "\n"


def appearance_to_text(theme: AppearanceTheme) -> str:
    """The document on one line, as a settings value or a snapshot holds it (``appearance_from_json`` reads it)."""
    return json.dumps(appearance_to_payload(theme), ensure_ascii=False, separators=(",", ":"))


def load_appearance_file(path: str | os.PathLike[str]) -> AppearanceTheme:
    """One whole document, or an error (``OSError``, ``UnicodeDecodeError`` or ``ThemeFileError``); never a part."""
    return appearance_from_json(Path(path).read_text(encoding="utf-8"))


def save_appearance_file(theme: AppearanceTheme, path: str | os.PathLike[str]) -> Path:
    """Atomically write one document, flushed to the disk: a reader sees the old file or the new one."""
    return write_theme_text(path, appearance_to_json(theme), APPEARANCE_FILE_EXTENSION)


def write_theme_text(path: str | os.PathLike[str], text: str, extension: str) -> Path:
    """One theme document of any of the three kinds, whole and flushed to the disk, under its kind's extension."""
    target = Path(path)
    if target.suffix.lower() != extension:
        raise ValueError(f"this kind of theme file must use {extension}")
    atomic_write_bytes(target, text.encode("utf-8"), durable=True)
    return target


def theme_files_in(directory: str | os.PathLike[str], extension: str) -> tuple[Path, ...]:
    """The files of one kind in a folder, in one order whatever the disk gives, none of them read."""
    root = Path(directory)
    if not root.is_dir():
        return ()
    return tuple(sorted((path for path in root.iterdir() if path.is_file() and path.suffix.lower() == extension),
                        key=lambda path: (path.name.casefold(), path.name)))


__all__ = [
    "APPEARANCE_FILE_EXTENSION", "APPEARANCE_FILE_FORMAT", "APPEARANCE_SCHEMA_VERSION", "AppearanceTheme",
    "SettingsScope", "ThemeFileError", "WidgetScope", "appearance_from_json", "appearance_from_payload",
    "appearance_to_json", "appearance_to_payload", "appearance_to_text", "load_appearance_file",
    "save_appearance_file",
]
