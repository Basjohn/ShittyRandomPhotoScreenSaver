"""The older theme pairs, read as input only: ``.srtheme`` and ``.srwtheme`` files and the settings that chose them.

Until 22 Dec 2026 the Settings window and the widgets had a theme each, two catalogues, a link between them and a Custom
copy. ``ui/appearance_conversion.py`` turns that into Appearance Themes once, and ``tools/generate_appearance_themes.py``
builds the shipped documents from the shipped pairs. Nothing else reads this module: it decides what the older code
would have drawn and nothing more. It goes when the older files and settings go
(``Docs/Architecture/Persisted_Input_Compatibility.md``).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from typing import Any

from core.settings.older_theme_input_compat import OLDER_SETTINGS_KEYS, OLDER_WIDGET_ROOT
from ui.appearance_catalog import SHIPPED_ID_PREFIX, plain_name
from ui.settings_theme_io import (
    SETTINGS_THEME_FILE_EXTENSION, discover_settings_theme_files, load_settings_theme_file,
)
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, strip_material_tag
from ui.widget_theme_io import (
    WIDGET_THEME_FILE_EXTENSION, discover_widget_theme_files, load_widget_theme_file, widget_theme_from_payload,
)
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME, DEFAULT_DARK_WIDGET_THEME_ID

OLDER_BUILTIN_SETTINGS_ID = "builtin:default-dark"
OLDER_CUSTOM_ID = "custom"
#: What a fresh profile of the older code selected: a stored profile that lacks a key had this.
OLDER_DEFAULT_SETTINGS_ID = "file:Default Dark [Single] [Glass].srtheme"
OLDER_DEFAULT_WIDGET_ID = "mirror:file:Default Dark [Single] [Glass].srtheme"
#: The compiled themes' own files: serialisations of the built-in, never a choice.
_CANONICAL_FILES = frozenset({"default dark.srtheme", "default dark.srwtheme"})
_WIDGETS_FOLDER = "widgets"
#: Folder in a theme root -> the ending of the older files in it.
OLDER_THEME_SUFFIXES = {"": SETTINGS_THEME_FILE_EXTENSION, _WIDGETS_FOLDER: WIDGET_THEME_FILE_EXTENSION}


def is_canonical_file(name: str) -> bool:
    return name.casefold() in _CANONICAL_FILES


def shipped_appearance_id(name: str) -> str:
    """The ID of the shipped document made from the older theme ``name`` (a file stem or a theme's name)."""
    return SHIPPED_ID_PREFIX + re.sub(r"[^a-z0-9]+", "-", plain_name(name).casefold()).strip("-")


def means_theme(name: str, theme: str) -> bool:
    """Whether an older name meant the theme called ``theme``: the same name on any material, with or without its other
    tags, or as an ID spells it. A name that only reduces to the same ID (``Alpha \u2605``, ``Alpha [Mine]``) is another's."""
    ours = strip_material_tag(theme), plain_name(theme), shipped_appearance_id(theme).removeprefix(SHIPPED_ID_PREFIX)
    return strip_material_tag(name).casefold() in {each.casefold() for each in ours}


def older_id_name(theme_id: str) -> str:
    """The theme name an older stored ID carries: ``mirror:file:Alpha [Glass].srtheme``, ``widget:material:alpha``."""
    prefix, _, name = theme_id.removeprefix("mirror:").partition(":")
    return Path(name).stem if prefix == "file" else name.rpartition(":")[2]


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
                                    if not is_canonical_file(path.name))
        self.widget_paths = tuple(path for path in discover_widget_theme_files(Path(root) / _WIDGETS_FOLDER)
                                  if not is_canonical_file(path.name))
        #: Files that could not be read, and why; ``blocked`` are those the system would not open (they may open later).
        self.faults: dict[Path, str] = {}
        self.blocked: set[Path] = set()
        self._settings: dict[Path, OlderTheme | None] = {}
        self._widgets: dict[str, OlderTheme] | None = None
        self._widget_files: dict[Path, OlderTheme] = {}

    def _load(self, path: Path, load, theme_id=None) -> OlderTheme | None:
        try:
            theme = load(path)
        except (OSError, TypeError, ValueError) as exc:
            self.faults[path] = f"{path.name}: {exc}"
            if isinstance(exc, OSError) and not isinstance(exc, FileNotFoundError):
                self.blocked.add(path)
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
                if found is not None:
                    self._widget_files[path] = found
                    if self._widgets.setdefault(found.theme_id, found) is not found:
                        self.faults[path] = f"{path.name}: duplicate Widget theme ID {found.theme_id!r}"
        return self._widgets

    def widget_file(self, path: Path) -> OlderTheme | None:
        """What one Widget file holds, also when another file has its ID."""
        return self._widget_files.get(path) if self.widgets is not None else None

    @property
    def unopened_widgets(self) -> list[Path]:
        return [path for path in self.widget_paths if path in self.blocked] if self.widgets is not None else []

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

    def renamed_widget(self, theme_id: str) -> OlderTheme | None:
        """The one Widget theme that belongs to the theme of a stored ID under another material. An install replaced
        the Widget files in place, so a theme shipped on a new material left its older Settings file with no partner."""
        def base(value: str | None) -> str:
            return strip_material_tag(older_id_name(value)).casefold() if value and "file:" in value else ""

        wanted = base(theme_id)
        if not wanted:
            return None
        found = [theme for theme in self.widgets.values() if base(theme.theme.linked_settings_theme_id) == wanted]
        return found[0] if len(found) == 1 else None


def older_custom(payload: Mapping[str, Any] | None) -> OlderTheme:
    """The stored Custom Widget theme, or an error that says what is wrong with it."""
    from core.settings.stored_values import thaw

    if not payload:
        raise ValueError("no Custom Widget theme is stored")
    return OlderTheme(OLDER_CUSTOM_ID, widget_theme_from_payload(thaw(payload)))


@dataclass(frozen=True, slots=True)
class OlderPair:
    """What the older code drew for a selection. A fault says why its side is only the compiled fallback ("" when it is
    not). A side is ``loose`` when it is not certainly the chosen one: the chosen theme's successor under another
    material, or what was found while a Widget file that may be the theme's partner could not be opened."""

    settings: OlderTheme
    widgets: OlderTheme
    settings_fault: str = ""
    widgets_fault: str = ""
    settings_loose: bool = False
    widgets_loose: bool = False

    @property
    def fault(self) -> str:
        return "; ".join(filter(None, (self.settings_fault, self.widgets_fault)))


def _older_widgets(selection: OlderSelection, settings: OlderTheme, themes: OlderThemes) -> tuple[OlderTheme | None, str, bool]:
    """(the Widget theme, why there is none, whether it is a loose one), in the older code's order; a renamed theme
    stands where the older one would have been."""
    synced, wanted = selection.keep_synced, selection.widget_id
    found = themes.linked_widget(settings.theme_id) if synced else None
    if found is not None:
        return found, "", False
    doubt = synced and bool(themes.unopened_widgets)
    if wanted != OLDER_CUSTOM_ID:
        found = themes.widget_by_id(wanted)
    if found is not None:
        return found, "", doubt
    found = themes.renamed_widget(settings.theme_id) if synced else None
    if found is None and wanted == OLDER_CUSTOM_ID:
        try:
            return older_custom(selection.custom), "", doubt
        except (TypeError, ValueError) as exc:
            return None, f"the Custom Widget theme cannot be read: {exc}", doubt
    found = found or themes.renamed_widget(wanted)
    return found, "" if found is not None else f"the Widget theme {wanted!r} is missing or cannot be read", True


def resolve_older_pair(selection: OlderSelection, themes: OlderThemes) -> OlderPair:
    """The pair the older code drew from one theme root, its compiled fallback included."""
    settings, settings_fault = themes.settings_by_id(selection.settings_id), ""
    if settings is None:
        settings_fault = f"the Settings theme {selection.settings_id!r} is missing or cannot be read"
    settings_loose = settings is None or settings.theme_id != selection.settings_id
    settings = settings or OlderTheme(OLDER_BUILTIN_SETTINGS_ID, DEFAULT_DARK_SETTINGS_THEME)
    # With the Settings file gone, the partner is still the one its name says.
    linked_to = replace(settings, theme_id=selection.settings_id) if settings_fault else settings
    widgets, widgets_fault, widgets_loose = _older_widgets(selection, linked_to, themes)
    return OlderPair(settings, widgets or OlderTheme(DEFAULT_DARK_WIDGET_THEME_ID, DEFAULT_DARK_WIDGET_THEME),
                     settings_fault, widgets_fault, settings_loose, widgets_loose)


def resolve_older_pair_in(selection: OlderSelection, roots: Sequence[OlderThemes]) -> OlderPair:
    """The pair from the root that holds it best, the first on a tie: whole and by its own name, whole under a new
    material, then side by side from whichever root has each."""
    pairs = [resolve_older_pair(selection, themes) for themes in roots]
    best = min(pairs, key=lambda pair: (bool(pair.settings_fault) + bool(pair.widgets_fault),
                                        pair.settings_loose or pair.widgets_loose))
    for name in ("settings", "widgets"):
        if getattr(best, f"{name}_fault"):
            other = next((pair for pair in pairs if not getattr(pair, f"{name}_fault")), None)
            if other is not None:
                best = replace(best, **{key: getattr(other, key) for key in (name, f"{name}_fault", f"{name}_loose")})
    return best


__all__ = [
    "OLDER_BUILTIN_SETTINGS_ID", "OLDER_CUSTOM_ID", "OLDER_DEFAULT_SETTINGS_ID", "OLDER_DEFAULT_WIDGET_ID",
    "OLDER_SETTINGS_KEYS", "OLDER_THEME_SUFFIXES", "OLDER_WIDGET_ROOT", "OlderPair", "OlderSelection", "OlderTheme",
    "OlderThemes", "is_canonical_file", "means_theme", "older_custom", "older_id_name", "resolve_older_pair", "resolve_older_pair_in",
    "shipped_appearance_id",
]
