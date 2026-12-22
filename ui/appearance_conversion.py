"""The one conversion of a profile's older theme pair into an Appearance Theme, without changing how anything looks.

``SettingsManager`` calls :func:`convert_profile` while it loads a profile that still holds the older theme keys, before
defaults are merged; an older ``.sst`` snapshot goes through :func:`convert_snapshot` when it is imported. Design:
``Docs/Tasks/Design/M4_Appearance.md``, "The design of section 3".

The older files are looked for in every theme root a build of SRPSS on this computer reads: an installed product and a
checkout share the profile but not the root. A selected theme no file holds any more does not wait: the shipped document
of its name draws it, or the compiled fallback the older code drew, and the report says so. Only what can still change
waits: a file the system would not open, no shipped documents, a write that failed.

The order is the safety. Nothing is written before the older selection resolves; documents are written only after the
backup has been read back; and the caller stores the returned root, the only switch, only after every document has been
read back and draws what the older pair drew. Any failure raises :class:`ConversionHeld`, which carries the document
the older pair drew, so the look stays and the next launch tries again. Backups and documents are named after their
content, so a repeat, or a second process, finds and reuses them; a file that holds anything else is somebody's work and
is never written over (:func:`placed_document`).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.settings.older_theme_input_compat import CONVERSION_WAITS
from core.settings.stored_values import thaw
from core.utils.atomic_files import atomic_write_bytes
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE, USER_ID_PREFIX, AppearanceCatalog, AppearanceFolders, appearance_filename, appearance_folders,
    build_appearance_catalog, plain_name,
)
from ui.appearance_older_themes import (
    OLDER_BUILTIN_SETTINGS_ID, OLDER_CUSTOM_ID, OLDER_DEFAULT_SETTINGS_ID, OLDER_SETTINGS_KEYS, OLDER_WIDGET_ROOT,
    OlderPair, OlderSelection, OlderTheme, OlderThemes, older_custom, older_id_name, resolve_older_pair_in,
    shipped_appearance_id,
)
from ui.appearance_projection import appearance_from_projections, project_appearance
from ui.appearance_theme import AppearanceTheme, appearance_to_payload, load_appearance_file, save_appearance_file
from ui.settings_theme_paths import theme_directories_of_every_build
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME_ID

logger = get_logger(__name__)


class ConversionHeld(RuntimeError):
    """Nothing was switched. ``document`` draws what the older pair drew (None: not even that could be read)."""

    def __init__(self, reason: str, document: AppearanceTheme | None) -> None:
        super().__init__(reason)
        self.document = document


@dataclass(frozen=True, slots=True)
class ConversionReport:
    """What a finished conversion did, for the log and the Themes page. ``lost`` says what of the older choice no file
    held any more; ``carried`` is False when the user had chosen a new theme before it could run."""

    root: Mapping[str, Any]
    selected_name: str
    lost: str = ""
    carried: bool = True
    saved: tuple[AppearanceTheme, ...] = ()
    notes: tuple[str, ...] = ()


def user_document(theme: AppearanceTheme) -> AppearanceTheme:
    """``theme`` as a document the user owns: its ID is the hash of everything else it holds, in no order (a snapshot
    sorts its keys)."""
    held = json.dumps({**appearance_to_payload(theme), "theme_id": ""}, sort_keys=True, separators=(",", ":"))
    return replace(theme, theme_id=USER_ID_PREFIX + hashlib.sha256(held.encode("utf-8")).hexdigest()[:16])


def placed_document(theme: AppearanceTheme, folder: Path) -> AppearanceTheme:
    """``theme`` as this folder can take it: under its own ID, or numbered beside a file of that name which holds
    something else (a document its user edited by hand). Writes nothing."""
    placed, number = theme, 1
    while _file_holds(Path(folder) / appearance_filename(placed.theme_id), placed) is False:
        number += 1
        placed = user_document(replace(theme, name=f"{theme.name} ({number})"))
    return placed


def save_user_document(theme: AppearanceTheme, folder: Path) -> Path:
    """Write a placed user document unless it is there already, and read it back whole. A file that holds anything
    else is refused, never written over."""
    path = Path(folder) / appearance_filename(theme.theme_id)
    held = _file_holds(path, theme)
    if held is None:
        _write_and_check(path, lambda: save_appearance_file(theme, path), lambda: _file_holds(path, theme) is True)
    elif not held:
        raise OSError(f"{path} already holds another theme")
    return path


def _file_holds(path: Path, theme: AppearanceTheme) -> bool | None:
    """Whether the file holds exactly ``theme``; None when there is no such file. One that cannot be opened raises."""
    try:
        return load_appearance_file(path) == theme
    except FileNotFoundError:
        return None
    except ValueError:
        return False


def _write_and_check(path: Path, write: Callable[[], Any], is_there: Callable[[], bool]) -> None:
    """Write and read back. A second process may be writing the same bytes to the same name; Windows then refuses one
    of the two, and that one's work is done as well."""
    try:
        write()
    except OSError:
        if not path.is_file() or not is_there():
            raise
    else:
        if not is_there():
            raise OSError(f"{path} does not hold what was written to it")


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


def _with_shipped_halves(pair: OlderPair, selection: OlderSelection, shipped: AppearanceCatalog) -> OlderPair:
    """``pair`` with each half no file holds taken from the shipped document of its theme's name, where there is one:
    that is what the user last saw. Without one it keeps the compiled fallback the older code drew."""
    def half(theme_id: str, side: int) -> OlderTheme | None:
        entry = shipped.entry_by_id(shipped_appearance_id(older_id_name(theme_id)))
        return None if entry is None else OlderTheme(theme_id, project_appearance(entry.theme)[side])

    found = {}
    if pair.settings_fault:
        found["settings"] = half(selection.settings_id, 0)
    if pair.widgets_fault and selection.widget_id != OLDER_CUSTOM_ID:
        found["widgets"] = (half(selection.settings_id, 1) if selection.keep_synced else None) or half(selection.widget_id, 1)
    return replace(pair, **{side: theme for side, theme in found.items() if theme is not None})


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


def _older_name(theme_id: str, roots: Sequence[OlderThemes]) -> str:
    """The name of the theme an older stored ID meant: its file's, or the one the ID carries."""
    found = next(filter(None, (themes.widget_by_id(theme_id) for themes in roots)), None)
    return older_id_name(theme_id) if found is None or found.path is None else found.path.stem


def _plan(selection: OlderSelection, roots: Sequence[OlderThemes], shipped: AppearanceCatalog, pair: OlderPair,
          folder: Path, *, chosen: bool, user_files: bool) -> _Plan:
    documents: dict[str, tuple[AppearanceTheme, OlderPair]] = {}
    by_older_id = {OLDER_BUILTIN_SETTINGS_ID: BUILTIN_APPEARANCE.theme_id,
                   DEFAULT_DARK_WIDGET_THEME_ID: BUILTIN_APPEARANCE.theme_id}
    notes: list[str] = [pair.fault] if pair.fault else []

    def document_of(source: OlderPair) -> AppearanceTheme:
        found = _document_of(source, shipped)
        if found.theme_id.startswith(USER_ID_PREFIX):
            found = placed_document(found, folder)
            documents.setdefault(found.theme_id, (found, source))
        return found

    selected = None if chosen else document_of(pair)
    if selection.custom is not None:
        try:
            by_older_id[OLDER_CUSTOM_ID] = document_of(OlderPair(pair.settings, older_custom(selection.custom))).theme_id
        except (TypeError, ValueError) as exc:
            notes.append(f"the stored Custom Widget theme cannot be read: {exc}")
    if user_files:
        for themes in roots:
            _plan_user_files(themes, roots, shipped, document_of, by_older_id, notes)

    favourites: dict[str, None] = {}
    for theme_id in (*selection.favourites.get("settings", ()), *selection.favourites.get("widgets", ())):
        found = by_older_id.get(theme_id)
        if found is None:
            entry = shipped.entry_by_id(shipped_appearance_id(_older_name(theme_id, roots)))
            found = entry.theme_id if entry is not None else ""
        if found:
            favourites[found] = None
        else:
            notes.append(f"the favourite {theme_id!r} is no theme any more")
    return _Plan(selected, tuple(documents.values()), tuple(favourites), tuple(notes))


def _plan_user_files(themes: OlderThemes, roots: Sequence[OlderThemes], shipped: AppearanceCatalog,
                     document_of: Callable[[OlderPair], AppearanceTheme], by_older_id: dict[str, str],
                     notes: list[str]) -> None:
    """A document for every theme file of one root SRPSS did not ship. One with no partner in any root gets the default
    theme's other half."""
    paths = _user_files(themes, shipped)
    if not paths:
        return
    default = shipped.entry_by_id(shipped_appearance_id(older_id_name(OLDER_DEFAULT_SETTINGS_ID))).theme
    default_settings, default_widgets = (
        OlderTheme(default.theme_id, half) for half in project_appearance(default))
    paired = set()
    for path in paths:
        if path not in themes.settings_paths:
            continue
        theme = themes.settings_theme(path)
        if theme is None:
            continue
        partner = next(filter(None, (each.linked_widget(theme.theme_id) for each in (themes, *roots))), None)
        document_id = document_of(OlderPair(theme, partner or default_widgets)).theme_id
        by_older_id.setdefault(theme.theme_id, document_id)
        if partner is not None:
            paired.add(partner.theme_id)
            by_older_id.setdefault(partner.theme_id, document_id)
    for path in paths:
        widget = next((theme for theme in themes.widgets.values() if theme.path == path), None)
        if widget is not None and widget.theme_id not in paired:
            by_older_id.setdefault(widget.theme_id, document_of(OlderPair(default_settings, widget)).theme_id)
    notes += [f"{fault} (kept in the backup)" for path, fault in themes.faults.items()
              if path in paths and path not in themes.blocked]


def _user_files(themes: OlderThemes, shipped: AppearanceCatalog) -> list[Path]:
    """The older files whose names no shipped document has."""
    return [path for path in (*themes.settings_paths, *themes.widget_paths)
            if shipped.entry_by_id(shipped_appearance_id(path.stem)) is None]


# The backup -----------------------------------------------------------------------------------------------------------

def _write_backup(profile_dir: Path, older_values: Mapping[str, Any], files: Mapping[str, bytes]) -> str:
    """Copy the older values and files to ``backups/themes-<hash>``, read every byte back, and return the name."""
    content = dict(files)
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
            _write_and_check(target, lambda: atomic_write_bytes(target, data, durable=True),
                             lambda: target.read_bytes() == data)
    return folder_name


def _backup_files(roots: Sequence[OlderThemes], shipped: AppearanceCatalog, pair: OlderPair,
                  notes: list[str]) -> dict[str, bytes]:
    """The backup's files by name: this build's root as it is, and from another root what the first does not hold."""
    content: dict[str, bytes] = {}
    for number, themes in enumerate(roots):
        for path in sorted(_files_to_keep(themes, shipped, pair)):
            try:
                data = path.read_bytes()
            except OSError as exc:
                if path in (pair.settings.path, pair.widgets.path):
                    raise
                notes.append(f"{path.name} could not be opened, so it stays where it is and is not in the backup: {exc}")
                continue
            name = ("widgets/" if path in themes.widget_paths else "") + path.name
            if content.get(name) != data:
                content[name if number == 0 else f"other-root-{number}/{name}"] = data
    return content


def _files_to_keep(themes: OlderThemes, shipped: AppearanceCatalog, pair: OlderPair) -> set[Path]:
    """What the conversion reads or leaves behind in one root: the selected files, the user's own, and every file under
    a shipped name that draws something else than what ships now."""
    files = {theme.path for theme in (pair.settings, pair.widgets)
             if theme.path in themes.settings_paths or theme.path in themes.widget_paths}
    files.update(_user_files(themes, shipped))
    for theme in filter(None, (*map(themes.settings_theme, themes.settings_paths), *themes.widgets.values())):
        entry = shipped.entry_by_id(theme.shipped_id)
        if entry is not None:
            settings, widgets = project_appearance(entry.theme)
            if not (widgets if theme.path in themes.widget_paths else settings).draws_like(theme.theme):
                files.add(theme.path)
    files.update(themes.faults)
    return files


# The two entry points -------------------------------------------------------------------------------------------------

def _older_roots(folders: AppearanceFolders) -> list[OlderThemes]:
    return [OlderThemes(folder) for folder in theme_directories_of_every_build(folders.shipped) or (folders.shipped,)]


def _refuse_unopened(pair: OlderPair, roots: Sequence[OlderThemes]) -> None:
    """A selection that was not found as chosen while a file could not be opened may be found by the next launch."""
    if not pair.exact:
        blocked = [themes.faults[path] for themes in roots for path in sorted(themes.blocked)]
        if blocked:
            raise OSError("; ".join(filter(None, (pair.fault, *blocked))))


def _shipped_catalog(folders: AppearanceFolders) -> AppearanceCatalog:
    return build_appearance_catalog(AppearanceFolders(folders.shipped))


def _require_folders(shipped: AppearanceCatalog, folders: AppearanceFolders) -> None:
    if folders.user is None:
        raise OSError("this profile has no folder for the user's own themes")
    if shipped.entry_by_id(shipped_appearance_id(older_id_name(OLDER_DEFAULT_SETTINGS_ID))) is None:
        raise OSError(f"the shipped Appearance Themes are not in {folders.shipped}")


def _write_documents(plan: _Plan, folder: Path) -> None:
    for document, pair in plan.documents:
        if not _draws(load_appearance_file(save_user_document(document, folder)), pair):
            raise ValueError(f"the document made for {document.name!r} does not draw what the older pair drew")


def _root(selected_id: str, favourites, conversion: str, custom: str = "") -> dict[str, Any]:
    return {"selected_id": selected_id, "custom": custom, "favourites": list(favourites), "conversion": conversion}


def pending_root() -> dict[str, Any]:
    """What a profile holds while its conversion waits."""
    return _root("", (), CONVERSION_WAITS)


def convert_older_themes(*, ui: Any, widget_theme: Any, waiting: Mapping[str, Any] | None, profile_dir: Path,
                         folders: AppearanceFolders) -> ConversionReport | None:
    """Convert one profile's older theme settings into the ``appearance`` root the caller must store.

    None when there is nothing older. ``waiting`` is the root of an earlier attempt that was held; a theme the user
    chose since then stays chosen. It may have no older keys beside it (the settings file that held them was refused):
    the user's theme files are carried over all the same. Raises :class:`ConversionHeld` when any step fails.
    """
    selection = OlderSelection.read(ui, widget_theme) or (OlderSelection.read({}, {}) if waiting is not None else None)
    if selection is None:
        return None
    waiting = waiting or {}
    chosen = str(waiting.get("selected_id") or "")
    document = None
    try:
        roots, shipped, notes = _older_roots(folders), _shipped_catalog(folders), []
        pair = _with_shipped_halves(resolve_older_pair_in(selection, roots), selection, shipped)
        document = appearance_from_projections(pair.settings.theme, pair.widgets.theme, theme_id="held",
                                               name=_pair_name(pair, AppearanceCatalog(())))
        if not chosen:
            _refuse_unopened(pair, roots)
        _require_folders(shipped, folders)
        plan = _plan(selection, roots, shipped, pair, folders.user, chosen=bool(chosen), user_files=True)
        older = {key: thaw(ui[key]) for key in OLDER_SETTINGS_KEYS if isinstance(ui, Mapping) and key in ui}
        backup = _write_backup(profile_dir, {"ui": older, OLDER_WIDGET_ROOT: thaw(widget_theme)},
                               _backup_files(roots, shipped, pair, notes))
        _write_documents(plan, folders.user)
    except (OSError, TypeError, ValueError) as exc:
        raise ConversionHeld(str(exc), document) from exc
    selected = chosen or plan.selected.theme_id
    return ConversionReport(
        root=_root(selected, dict.fromkeys((*(waiting.get("favourites") or ()), *plan.favourites)), backup,
                   waiting.get("custom") or ""),
        selected_name=plan.selected.name if plan.selected is not None else selected,
        lost="" if chosen else pair.fault, carried=not chosen,
        saved=tuple(document for document, _pair in plan.documents), notes=(*plan.notes, *notes))


def convert_snapshot(*, ui: Any, widget_theme: Any, folders: AppearanceFolders, write: bool = True) -> ConversionReport:
    """The same for an imported older snapshot: its file is its own backup, and its themes are this machine's files.
    ``write=False`` says what it would become and writes nothing."""
    selection = OlderSelection.read(ui, widget_theme)
    if selection is None:
        raise ConversionHeld("the snapshot holds no older theme", None)
    try:
        roots, shipped = _older_roots(folders), _shipped_catalog(folders)
        pair = resolve_older_pair_in(selection, roots)
        if pair.fault:                                     # here the theme in use stays; nothing has to be made up
            raise ValueError(pair.fault)
        _require_folders(shipped, folders)
        plan = _plan(selection, roots, shipped, pair, folders.user, chosen=False, user_files=False)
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


def _finished_elsewhere(settings) -> dict[str, Any] | None:
    """The converted root another process (a second first launch) has stored for this profile meanwhile, or None."""
    from core.settings.owner_files import load_profile_files

    try:
        stored = load_profile_files(settings.get_storage_path(), settings.get_application_name()).snapshot.get("appearance")
    except OSError:
        return None
    return dict(stored) if isinstance(stored, Mapping) and stored.get("conversion") else None


def convert_profile(settings, *, ui: Any, widget_theme: Any, waiting: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The root ``settings`` must store, or None when it has nothing older. A held conversion gives the waiting root
    back as it was, or a new one, so defaults cannot put a theme the user never chose in its place; it never takes the
    place of a conversion another process has finished."""
    path = settings.get_storage_path()
    try:
        report = convert_older_themes(ui=ui, widget_theme=widget_theme, waiting=waiting, profile_dir=path.parent,
                                      folders=appearance_folders(settings))
    except ConversionHeld as held:
        finished = _finished_elsewhere(settings)
        if finished is not None:
            logger.info("[APPEARANCE] Another start of this profile converted its themes first; this one follows (%s)", held)
            return finished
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
    "convert_snapshot", "pending_root", "placed_document", "save_user_document", "user_document",
]
