"""The older theme pairs, read as input only: ``.srtheme`` and ``.srwtheme`` files and the settings that chose them.

Until 22 Dec 2026 the Settings window and the widgets had a theme each, two catalogues, a link between them and a Custom
copy. ``ui/appearance_conversion.py`` turns that into Appearance Themes once, and ``tools/generate_appearance_themes.py``
builds the shipped documents from the shipped pairs. Nothing else reads this module: it decides what the older code
would have drawn and nothing more. It goes when the older files and settings go
(``Docs/Architecture/Persisted_Input_Compatibility.md``).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

from ui.appearance_catalog import SHIPPED_ID_PREFIX
from ui.settings_theme_io import discover_settings_theme_files, load_settings_theme_file
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, strip_material_tag
from ui.widget_theme_io import discover_widget_theme_files, load_widget_theme_file, widget_theme_from_payload
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME, DEFAULT_DARK_WIDGET_THEME_ID

OLDER_SETTINGS_KEYS = ("settings_theme_selection", "theme_favourites")    # under ``ui``
OLDER_WIDGET_ROOT = "widget_theme"
OLDER_BUILTIN_SETTINGS_ID = "builtin:default-dark"
OLDER_CUSTOM_ID = "custom"
#: What a fresh profile of the older code selected: a stored profile that lacks a key had this.
OLDER_DEFAULT_SETTINGS_ID = "file:Default Dark [Single] [Glass].srtheme"
OLDER_DEFAULT_WIDGET_ID = "mirror:file:Default Dark [Single] [Glass].srtheme"
#: The compiled themes' own files: serialisations of the built-in, never a choice.
_CANONICAL_FILES = frozenset({"default dark.srtheme", "default dark.srwtheme"})
_TAGS_RE = re.compile(r"(?:\s*\[[^\]]*\])+\s*$")


def plain_name(name: str) -> str:
    """A theme's name without its trailing tags: ``Pearl Blush [Three-Tone] [Glass]`` is ``Pearl Blush``."""
    return _TAGS_RE.sub("", str(name).strip()).strip() or str(name).strip()


def shipped_appearance_id(name: str) -> str:
    """The ID of the shipped document made from the older theme ``name`` (a file stem or a theme's name)."""
    return SHIPPED_ID_PREFIX + re.sub(r"[^a-z0-9]+", "-", plain_name(name).casefold()).strip("-")


@dataclass(frozen=True, slots=True)
class OlderTheme:
    """One older theme: its stored ID, its projection and its file (None for the compiled one and for Custom)."""

    theme_id: str
    theme: Any
    path: Path | None = None

    @property
    def shipped_id(self) -> str:
        return shipped_appearance_id(self.path.stem if self.path is not None else self.theme.name)


def _text(value: Any, default: str) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else default


def _flag(value: Any, default: bool) -> bool:
    if isinstance(value, str):
        return {"1": True, "true": True, "yes": True, "on": True,
                "0": False, "false": False, "no": False, "off": False}.get(value.strip().lower(), default)
    return default if value is None else bool(value)


@dataclass(frozen=True, slots=True)
class OlderSelection:
    """The older settings values, read the way the older code read them."""

    settings_id: str
    widget_id: str
    keep_synced: bool
    custom: Mapping[str, Any] | None
    favourites: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @classmethod
    def read(cls, ui: Any, widget_theme: Any) -> "OlderSelection | None":
        """The selection two stored roots hold, or None when neither holds any part of one."""
        ui = ui if isinstance(ui, Mapping) else {}
        if not isinstance(widget_theme, Mapping) and not any(key in ui for key in OLDER_SETTINGS_KEYS):
            return None
        widget = widget_theme if isinstance(widget_theme, Mapping) else {}
        custom, stored = widget.get("custom"), ui.get("theme_favourites")
        stored = stored if isinstance(stored, Mapping) else {}
        lists = {kind: stored.get(kind) for kind in ("settings", "widgets")}
        return cls(
            settings_id=_text(ui.get("settings_theme_selection"), OLDER_DEFAULT_SETTINGS_ID),
            widget_id=_text(widget.get("selected_id"), OLDER_DEFAULT_WIDGET_ID),
            keep_synced=_flag(widget.get("keep_synced"), True),
            custom=custom if isinstance(custom, Mapping) and custom else None,
            favourites={kind: tuple(value for value in values if isinstance(value, str) and value)
                        if isinstance(values, (list, tuple)) else () for kind, values in lists.items()})


class OlderThemes:
    """The older files of one theme root. The Settings files are read on demand, the Widget files together: only a
    Widget file says its own ID and which Settings theme it belongs to."""

    def __init__(self, root: Path) -> None:
        self.settings_paths = tuple(path for path in discover_settings_theme_files(root)
                                    if path.name.casefold() not in _CANONICAL_FILES)
        self.widget_paths = tuple(path for path in discover_widget_theme_files(Path(root) / "widgets")
                                  if path.name.casefold() not in _CANONICAL_FILES)
        #: Files that could not be read, and why.
        self.faults: dict[Path, str] = {}
        self._settings: dict[Path, OlderTheme | None] = {}
        self._widgets: dict[str, OlderTheme] | None = None

    def _load(self, path: Path, load, theme_id=None) -> OlderTheme | None:
        try:
            theme = load(path)
        except (OSError, TypeError, ValueError) as exc:
            self.faults[path] = f"{path.name}: {exc}"
            return None
        return OlderTheme(theme_id or theme.theme_id, theme, path)

    def settings_theme(self, path: Path) -> OlderTheme | None:
        if path not in self._settings:
            self._settings[path] = self._load(path, load_settings_theme_file, f"file:{path.name}")
        return self._settings[path]

    @property
    def widgets(self) -> Mapping[str, OlderTheme]:
        if self._widgets is None:
            self._widgets = {}
            for path in self.widget_paths:
                found = self._load(path, load_widget_theme_file)
                if found is not None and self._widgets.setdefault(found.theme_id, found) is not found:
                    self.faults[path] = f"{path.name}: duplicate Widget theme ID {found.theme_id!r}"
        return self._widgets

    def settings_by_id(self, theme_id: str) -> OlderTheme | None:
        """The theme a stored Settings ID meant: its file, or the one theme of that name under another material."""
        if theme_id == OLDER_BUILTIN_SETTINGS_ID:
            return OlderTheme(theme_id, DEFAULT_DARK_SETTINGS_THEME)
        name = theme_id[len("file:"):] if theme_id.startswith("file:") else ""
        for path in self.settings_paths:
            if path.name == name:
                found = self.settings_theme(path)
                if found is not None:
                    return found
        stem = Path(name).stem
        base = strip_material_tag(stem)
        if not base or base == stem:
            return None
        found = [theme for path in self.settings_paths if strip_material_tag(path.stem).casefold() == base.casefold()
                 for theme in (self.settings_theme(path),) if theme is not None]
        return found[0] if len(found) == 1 else None

    def widget_by_id(self, theme_id: str) -> OlderTheme | None:
        if theme_id == DEFAULT_DARK_WIDGET_THEME_ID:
            return OlderTheme(theme_id, DEFAULT_DARK_WIDGET_THEME)
        return self.widgets.get(theme_id)

    def linked_widget(self, settings_id: str) -> OlderTheme | None:
        if settings_id == OLDER_BUILTIN_SETTINGS_ID:
            return self.widget_by_id(DEFAULT_DARK_WIDGET_THEME_ID)
        return next((found for found in self.widgets.values()
                     if found.theme.linked_settings_theme_id == settings_id), None)


def older_custom(payload: Mapping[str, Any] | None) -> OlderTheme:
    """The stored Custom Widget theme, or an error that says what is wrong with it."""
    from core.settings.stored_values import thaw

    if not payload:
        raise ValueError("no Custom Widget theme is stored")
    return OlderTheme(OLDER_CUSTOM_ID, widget_theme_from_payload(thaw(payload)))


@dataclass(frozen=True, slots=True)
class OlderPair:
    """What the older code drew for a selection; ``fault`` says why one side is only the fallback ("" when neither)."""

    settings: OlderTheme
    widgets: OlderTheme
    fault: str = ""


def resolve_older_pair(selection: OlderSelection, themes: OlderThemes) -> OlderPair:
    """The pair the older code drew, its compiled fallback included."""
    faults = []
    settings = themes.settings_by_id(selection.settings_id)
    if settings is None:
        faults.append(f"the Settings theme {selection.settings_id!r} is missing or cannot be read")
        settings = OlderTheme(OLDER_BUILTIN_SETTINGS_ID, DEFAULT_DARK_SETTINGS_THEME)
    widgets = themes.linked_widget(settings.theme_id) if selection.keep_synced else None
    if widgets is None and selection.widget_id == OLDER_CUSTOM_ID:
        try:
            widgets = older_custom(selection.custom)
        except (TypeError, ValueError) as exc:
            faults.append(f"the Custom Widget theme cannot be read: {exc}")
    elif widgets is None:
        widgets = themes.widget_by_id(selection.widget_id)
        if widgets is None:
            faults.append(f"the Widget theme {selection.widget_id!r} is missing or cannot be read")
    if widgets is None:
        widgets = OlderTheme(DEFAULT_DARK_WIDGET_THEME_ID, DEFAULT_DARK_WIDGET_THEME)
    return OlderPair(settings, widgets, "; ".join(faults))


__all__ = [
    "OLDER_DEFAULT_SETTINGS_ID", "OLDER_DEFAULT_WIDGET_ID", "OLDER_SETTINGS_KEYS", "OLDER_WIDGET_ROOT", "OlderPair",
    "OlderSelection", "OlderTheme", "OlderThemes", "older_custom", "plain_name", "resolve_older_pair",
    "shipped_appearance_id",
]
