"""The one conversion of a profile's older theme pair into an Appearance Theme, without changing how anything looks.

``SettingsManager`` calls :func:`convert_profile` while it loads a profile that still holds the older theme keys, before
defaults are merged; an older ``.sst`` snapshot goes through :func:`convert_snapshot` when it is imported. Design:
``Docs/Tasks/Design/M4_Appearance.md``, "The design of section 3".

The order is the safety. Nothing is written before the older selection resolves; documents are written only after the
backup has been read back; and the caller stores the returned root, the only switch, only after every document has been
read back and draws what the older pair drew. Any failure raises :class:`ConversionHeld`, which carries the document
the older pair drew, so the look stays and the next launch tries again. Backups and documents are named after their
content, so a repeat finds and reuses them.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.settings.stored_values import thaw
from core.utils.atomic_files import atomic_write_bytes
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE, USER_ID_PREFIX, AppearanceCatalog, AppearanceFolders, appearance_filename, appearance_folders,
    build_appearance_catalog, plain_name,
)
from ui.appearance_older_themes import (
    OLDER_BUILTIN_SETTINGS_ID, OLDER_CUSTOM_ID, OLDER_DEFAULT_SETTINGS_ID, OLDER_DEFAULT_WIDGET_ID, OLDER_SETTINGS_KEYS,
    OLDER_WIDGET_ROOT, OlderPair, OlderSelection, OlderThemes, older_custom, resolve_older_pair, shipped_appearance_id,
)
from ui.appearance_projection import appearance_from_projections, project_appearance
from ui.appearance_theme import AppearanceTheme, appearance_to_payload, load_appearance_file, save_appearance_file
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME_ID

logger = get_logger(__name__)


class ConversionHeld(RuntimeError):
    """Nothing was switched. ``document`` draws what the older pair drew (None: not even that could be read)."""

    def __init__(self, reason: str, document: AppearanceTheme | None) -> None:
        super().__init__(reason)
        self.document = document


@dataclass(frozen=True, slots=True)
class ConversionReport:
    """What a finished conversion did, for the log and the Themes page."""

    root: Mapping[str, Any]
    selected_name: str
    saved: tuple[AppearanceTheme, ...] = ()
    notes: tuple[str, ...] = ()


def user_document(theme: AppearanceTheme) -> AppearanceTheme:
    """``theme`` as a document the user owns: its ID is the hash of everything else it holds, in no order (a snapshot
    sorts its keys)."""
    held = json.dumps({**appearance_to_payload(theme), "theme_id": ""}, sort_keys=True, separators=(",", ":"))
    return replace(theme, theme_id=USER_ID_PREFIX + hashlib.sha256(held.encode("utf-8")).hexdigest()[:16])


def save_user_document(theme: AppearanceTheme, folder: Path) -> Path:
    """Write a user document unless it is there already, and read it back whole."""
    path = Path(folder) / appearance_filename(theme.theme_id)
    if not _holds(path, theme):
        save_appearance_file(theme, path)
        if not _holds(path, theme):
            raise OSError(f"{path} does not hold what was written to it")
    return path


def _holds(path: Path, theme: AppearanceTheme) -> bool:
    try:
        return load_appearance_file(path) == theme
    except (OSError, ValueError):
        return False


def _draws(document: AppearanceTheme, pair: OlderPair) -> bool:
    settings, widgets = project_appearance(document)
    return settings.draws_like(pair.settings.theme) and widgets.draws_like(pair.widgets.theme)


# Finding the document of a pair -----------------------------------------------------------------------------------------

def _pair_name(pair: OlderPair, shipped: AppearanceCatalog) -> str:
    """The name of the user document a pair becomes: after both themes, or after the one they share."""
    settings, widgets = pair.settings, pair.widgets
    base, link = plain_name(settings.theme.name), widgets.theme.linked_settings_theme_id
    if widgets.theme_id == OLDER_CUSTOM_ID:                 # it kept the link of the theme it was made from
        origin = base if link in (None, settings.theme_id) else plain_name(Path(link.removeprefix("file:")).stem)
        return f"{base} (edited)" if origin.casefold() == base.casefold() else f"{base} + {origin} (edited)"
    if link != settings.theme_id and widgets.shipped_id != settings.shipped_id:
        return f"{base} + {plain_name(widgets.theme.name)}"
    return settings.theme.name if shipped.entry_by_id(settings.shipped_id) is None else f"{base} (earlier look)"


def _document_of(pair: OlderPair, shipped: AppearanceCatalog, *, name: str | None = None) -> AppearanceTheme:
    """The shipped document that draws ``pair``, or a new user document that does."""
    for theme_id in dict.fromkeys((pair.settings.shipped_id, pair.widgets.shipped_id)):
        entry = shipped.entry_by_id(theme_id)
        if entry is not None and _draws(entry.theme, pair):
            return entry.theme
    if _draws(BUILTIN_APPEARANCE, pair):
        return BUILTIN_APPEARANCE
    return user_document(appearance_from_projections(
        pair.settings.theme, pair.widgets.theme, name=name or _pair_name(pair, shipped)))


@dataclass(frozen=True, slots=True)
class _Plan:
    selected: AppearanceTheme | None        # None: the user already chose while the conversion waited
    documents: tuple[tuple[AppearanceTheme, OlderPair], ...]      # user documents to write, each with its source
    favourites: tuple[str, ...]
    notes: tuple[str, ...]


def _older_name(theme_id: str, themes: OlderThemes) -> str:
    """The name an older stored ID carries, or "" when only its file would know."""
    theme_id = theme_id.removeprefix("mirror:")
    if theme_id.startswith("file:"):
        return Path(theme_id[len("file:"):]).stem
    found = themes.widget_by_id(theme_id)
    return "" if found is None or found.path is None else found.path.stem


def _plan(selection: OlderSelection, themes: OlderThemes, shipped: AppearanceCatalog, pair: OlderPair,
          *, chosen: bool, user_files: bool) -> _Plan:
    documents: dict[str, tuple[AppearanceTheme, OlderPair]] = {}
    by_older_id = {OLDER_BUILTIN_SETTINGS_ID: BUILTIN_APPEARANCE.theme_id,
                   DEFAULT_DARK_WIDGET_THEME_ID: BUILTIN_APPEARANCE.theme_id}
    notes: list[str] = [pair.fault] if pair.fault else []

    def document_of(source: OlderPair) -> AppearanceTheme:
        found = _document_of(source, shipped)
        if found.theme_id.startswith(USER_ID_PREFIX):
            documents.setdefault(found.theme_id, (found, source))
        return found

    selected = None if chosen else document_of(pair)
    if selection.custom is not None:
        try:
            by_older_id[OLDER_CUSTOM_ID] = document_of(OlderPair(pair.settings, older_custom(selection.custom))).theme_id
        except (TypeError, ValueError) as exc:
            notes.append(f"the stored Custom Widget theme cannot be read: {exc}")
    if user_files:
        _plan_user_files(themes, shipped, document_of, by_older_id, notes)

    favourites: dict[str, None] = {}
    for theme_id in (*selection.favourites.get("settings", ()), *selection.favourites.get("widgets", ())):
        found = by_older_id.get(theme_id)
        if found is None:
            name = _older_name(theme_id, themes)
            entry = shipped.entry_by_id(shipped_appearance_id(name)) if name else None
            found = entry.theme_id if entry is not None else ""
        if found:
            favourites[found] = None
        else:
            notes.append(f"the favourite {theme_id!r} is no theme any more")
    return _Plan(selected, tuple(documents.values()), tuple(favourites), tuple(notes))


def _plan_user_files(themes: OlderThemes, shipped: AppearanceCatalog, document_of: Callable[[OlderPair], AppearanceTheme],
                     by_older_id: dict[str, str], notes: list[str]) -> None:
    """A document for every theme file SRPSS did not ship. One with no partner gets the default theme's other half."""
    paths = _user_files(themes, shipped)
    if not paths:
        return
    default_settings = themes.settings_by_id(OLDER_DEFAULT_SETTINGS_ID)
    default_widgets = themes.widget_by_id(OLDER_DEFAULT_WIDGET_ID)
    paired = set()
    for path in paths:
        if path not in themes.settings_paths:
            continue
        theme = themes.settings_theme(path)
        if theme is None:
            continue
        partner = themes.linked_widget(theme.theme_id)
        half = partner or default_widgets
        if half is None:
            continue
        by_older_id[theme.theme_id] = document_of(OlderPair(theme, half)).theme_id
        if partner is not None:
            paired.add(partner.path)
            by_older_id[partner.theme_id] = by_older_id[theme.theme_id]
    for path in paths:
        widget = next((theme for theme in themes.widgets.values() if theme.path == path), None)
        if widget is not None and path not in paired and default_settings is not None:
            by_older_id[widget.theme_id] = document_of(OlderPair(default_settings, widget)).theme_id
    notes += [f"{fault} (kept in the backup)" for path, fault in themes.faults.items() if path in paths]


def _user_files(themes: OlderThemes, shipped: AppearanceCatalog) -> list[Path]:
    """The older files whose names no shipped document has."""
    return [path for path in (*themes.settings_paths, *themes.widget_paths)
            if shipped.entry_by_id(shipped_appearance_id(path.stem)) is None]


# The backup -----------------------------------------------------------------------------------------------------------

def _write_backup(profile_dir: Path, older_values: Mapping[str, Any], files: Mapping[str, Path]) -> str:
    """Copy the older values and files to ``backups/themes-<hash>``, read every byte back, and return the name."""
    content = {name: path.read_bytes() for name, path in files.items()}
    content["settings.json"] = json.dumps(older_values, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(content.items())}
    manifest = json.dumps({"what": "The theme files and settings SRPSS used before Appearance Themes",
                           "sha256": hashes}, indent=2).encode("utf-8")
    folder_name = "themes-" + hashlib.sha256(manifest).hexdigest()[:16]
    folder = Path(profile_dir) / "backups" / folder_name
    content["manifest.json"] = manifest                    # last: a folder with a manifest is a whole backup
    for name, data in content.items():
        target = folder / name
        if not target.is_file() or target.read_bytes() != data:
            atomic_write_bytes(target, data, durable=True)
        if target.read_bytes() != data:
            raise OSError(f"the backup {target} does not hold what was written to it")
    return folder_name


def _backup_files(themes: OlderThemes, shipped: AppearanceCatalog, pair: OlderPair) -> dict[str, Path]:
    """What the conversion reads or leaves behind: the selected files, the user's own, and every file under a shipped
    name that draws something else than what ships now."""
    files = {theme.path for theme in (pair.settings, pair.widgets) if theme.path is not None}
    files.update(_user_files(themes, shipped))
    for theme in filter(None, (*map(themes.settings_theme, themes.settings_paths), *themes.widgets.values())):
        entry = shipped.entry_by_id(theme.shipped_id)
        if entry is not None:
            settings, widgets = project_appearance(entry.theme)
            if not (widgets if theme.path in themes.widget_paths else settings).draws_like(theme.theme):
                files.add(theme.path)
    files.update(themes.faults)
    return {("widgets/" if path in themes.widget_paths else "") + path.name: path for path in files}


# The two entry points -------------------------------------------------------------------------------------------------

def _shipped_catalog(folders: AppearanceFolders) -> AppearanceCatalog:
    shipped = build_appearance_catalog(AppearanceFolders(folders.shipped))
    if shipped.entry_by_id(shipped_appearance_id(Path(OLDER_DEFAULT_SETTINGS_ID.removeprefix("file:")).stem)) is None:
        raise OSError(f"the shipped Appearance Themes are not in {folders.shipped}")
    return shipped


def _write_documents(plan: _Plan, folder: Path) -> None:
    for document, pair in plan.documents:
        if not _draws(load_appearance_file(save_user_document(document, folder)), pair):
            raise ValueError(f"the document made for {document.name!r} does not draw what the older pair drew")


def _root(selected_id: str, favourites, conversion: str, custom=None) -> dict[str, Any]:
    return {"selected_id": selected_id, "custom": custom, "favourites": list(favourites), "conversion": conversion}


def pending_root() -> dict[str, Any]:
    """What a profile holds while its conversion waits."""
    return _root("", (), "")


def convert_older_themes(*, ui: Any, widget_theme: Any, waiting: Mapping[str, Any] | None, profile_dir: Path,
                         folders: AppearanceFolders) -> ConversionReport | None:
    """Convert one profile's older theme settings into the ``appearance`` root the caller must store.

    None when there is nothing older. ``waiting`` is the root of an earlier attempt that was held; a theme the user
    chose since then stays chosen. Raises :class:`ConversionHeld` when any step fails.
    """
    selection = OlderSelection.read(ui, widget_theme)
    if selection is None:
        return None
    waiting = waiting or {}
    chosen = str(waiting.get("selected_id") or "")
    document = None
    try:
        themes = OlderThemes(folders.shipped)
        pair = resolve_older_pair(selection, themes)
        document = appearance_from_projections(pair.settings.theme, pair.widgets.theme, theme_id="held",
                                               name=_pair_name(pair, AppearanceCatalog(())))
        if pair.fault and not chosen:
            raise ValueError(pair.fault)
        if folders.user is None:
            raise OSError("this profile has no folder for the user's own themes")
        shipped = _shipped_catalog(folders)
        plan = _plan(selection, themes, shipped, pair, chosen=bool(chosen), user_files=True)
        older = {key: thaw(ui[key]) for key in OLDER_SETTINGS_KEYS if isinstance(ui, Mapping) and key in ui}
        backup = _write_backup(profile_dir, {"ui": older, OLDER_WIDGET_ROOT: thaw(widget_theme)},
                               _backup_files(themes, shipped, pair))
        _write_documents(plan, folders.user)
    except (OSError, TypeError, ValueError) as exc:
        raise ConversionHeld(str(exc), document) from exc
    selected = chosen or plan.selected.theme_id
    return ConversionReport(
        root=_root(selected, dict.fromkeys((*(waiting.get("favourites") or ()), *plan.favourites)), backup,
                   thaw(waiting.get("custom"))),
        selected_name=plan.selected.name if plan.selected is not None else selected,
        saved=tuple(document for document, _pair in plan.documents), notes=plan.notes)


def convert_snapshot(*, ui: Any, widget_theme: Any, folders: AppearanceFolders, write: bool = True) -> ConversionReport:
    """The same for an imported older snapshot: its file is its own backup, and its themes are this machine's files.
    ``write=False`` says what it would become and writes nothing."""
    selection = OlderSelection.read(ui, widget_theme)
    if selection is None:
        raise ConversionHeld("the snapshot holds no older theme", None)
    themes = OlderThemes(folders.shipped)
    pair = resolve_older_pair(selection, themes)
    if pair.fault or folders.user is None:
        raise ConversionHeld(pair.fault or "this profile has no folder for the user's own themes", None)
    try:
        plan = _plan(selection, themes, _shipped_catalog(folders), pair, chosen=False, user_files=False)
        if write:
            _write_documents(plan, folders.user)
    except (OSError, TypeError, ValueError) as exc:
        raise ConversionHeld(str(exc), None) from exc
    return ConversionReport(root=_root(plan.selected.theme_id, plan.favourites, "new"),
                            selected_name=plan.selected.name,
                            saved=tuple(document for document, _pair in plan.documents), notes=plan.notes)


# The profile's outcome in this process ----------------------------------------------------------------------------------

#: Settings file -> what its conversion did or why it waits; the Themes page tells it, a restart forgets it.
_outcomes: dict[Path, ConversionReport | ConversionHeld] = {}


def conversion_outcome(settings) -> ConversionReport | ConversionHeld | None:
    path = getattr(settings, "get_storage_path", None)
    return _outcomes.get(path()) if callable(path) else None


def convert_profile(settings, *, ui: Any, widget_theme: Any, waiting: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The root ``settings`` must store, or None when it has nothing older. A held conversion gives the waiting root
    back as it was, or a new one, so defaults cannot put a theme the user never chose in its place."""
    path = settings.get_storage_path()
    try:
        report = convert_older_themes(ui=ui, widget_theme=widget_theme, waiting=waiting, profile_dir=path.parent,
                                      folders=appearance_folders(settings))
    except ConversionHeld as held:
        _outcomes[path] = held
        logger.warning("[APPEARANCE] The older themes stay selected and are converted later: %s", held)
        return thaw(waiting) if waiting else pending_root()
    if report is None:
        return None
    _outcomes[path] = report
    logger.info("[APPEARANCE] Converted the older themes: selected=%s (%s) saved=%s backup=%s", report.root["selected_id"],
                report.selected_name, [document.name for document in report.saved], report.root["conversion"])
    for note in report.notes:
        logger.warning("[APPEARANCE] While converting the older themes: %s", note)
    return dict(report.root)


__all__ = [
    "ConversionHeld", "ConversionReport", "conversion_outcome", "convert_older_themes", "convert_profile",
    "convert_snapshot", "pending_root", "save_user_document", "user_document",
]
