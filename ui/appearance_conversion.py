"""Older theme pairs become Appearance Themes, without changing how anything looks.

``SettingsManager`` calls :func:`convert_profile` at every start, before defaults are merged; an older ``.sst`` snapshot
goes through :func:`convert_snapshot` when it is imported. Design: ``Docs/Tasks/Design/M4_Appearance.md``, "The design
of section 3".

Two things are converted. **The theme files** the user made, in every theme root a build of SRPSS on this computer
reads: whenever one appears, once each (``ui/appearance_older_files.py`` says which are new, and a start without any
opens no theme file). **The profile's older choice**, its favourites and its Custom: once a profile. A chosen theme or a
favourite whose file is not here is remembered by its older ID, in the place its document will take; the look without it
is drawn, and the start that finds the file takes it up, unless the user has chosen a theme since.

The order is the safety. Documents are written only after the backup has been read back; the ledger only after every
document has been read back and draws what the older pair drew; and the returned root, the only switch, is stored by the
caller last. A failure raises :class:`ConversionHeld`, which carries the document the older pair drew, so the look stays
and the next launch tries again. Backups and documents are named after their content, so a repeat, or a second process,
finds and reuses them; a file that holds anything else is somebody's work and is never written over
(:func:`placed_document`).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any

from core.logging.logger import get_logger
from core.settings.older_theme_input_compat import CONVERSION_WAITS, has_older_choice, is_older_theme_id
from core.settings.stored_values import thaw
from core.utils.atomic_files import atomic_write_bytes
from ui.appearance_catalog import (
    BUILTIN_APPEARANCE, CUSTOM_APPEARANCE_ID, USER_ID_PREFIX, AppearanceCatalog, AppearanceEntry, AppearanceFolders,
    appearance_filename, appearance_folders, build_appearance_catalog, plain_name,
)
from ui.appearance_older_files import OlderFiles, patiently
from ui.appearance_older_themes import (
    OLDER_BUILTIN_SETTINGS_ID, OLDER_CUSTOM_ID, OLDER_DEFAULT_SETTINGS_ID, OLDER_SETTINGS_KEYS, OLDER_WIDGET_ROOT,
    OlderPair, OlderSelection, OlderTheme, OlderThemes, means_theme, older_custom, older_id_name,
    resolve_older_pair_in, shipped_appearance_id,
)
from ui.appearance_projection import appearance_from_projections, project_appearance
from ui.appearance_theme import (
    AppearanceTheme, appearance_to_payload, appearance_to_text, load_appearance_file, save_appearance_file,
)
from ui.settings_theme_spec import strip_material_tag
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME_ID

logger = get_logger(__name__)


class ConversionHeld(RuntimeError):
    """Nothing was switched. ``document`` draws what the older pair drew (None: not even that could be read)."""

    def __init__(self, reason: str, document: AppearanceTheme | None) -> None:
        super().__init__(reason)
        self.document = document


@dataclass(frozen=True, slots=True)
class ConversionReport:
    """What a conversion did, for the log and the Themes page. ``root`` is None when it only read theme files. ``lost``
    says what of the older choice no file held, so a shipped document stands for it; ``carried`` is False when the choice
    was not carried over: the user had chosen a new theme before it could be, or its file is still to come."""

    root: Mapping[str, Any] | None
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


def document_is_here(theme: AppearanceTheme, folder: Path) -> bool:
    """Whether the file of ``theme``'s ID in this folder holds exactly ``theme``."""
    name = appearance_filename(theme.theme_id)
    return name is not None and _file_holds(Path(folder) / name, theme) is True


def _file_holds(path: Path, theme: AppearanceTheme) -> bool | None:
    """Whether the file holds exactly ``theme``; None when there is no such file. One that stays shut raises."""
    try:
        return patiently(lambda: load_appearance_file(path)) == theme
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

def _shipped_named(shipped: AppearanceCatalog, name: str) -> AppearanceEntry | None:
    """The shipped document of the theme an older name meant."""
    entry = shipped.entry_by_id(shipped_appearance_id(name))
    return entry if entry is not None and means_theme(name, entry.name) else None


def _title(theme: OlderTheme, shipped: AppearanceCatalog) -> str:
    """What an older theme is called: what it says itself, or its file's name when it only says a shipped theme's."""
    said = theme.theme.name
    if theme.path is not None and _shipped_named(shipped, said) and not _shipped_named(shipped, theme.path.stem):
        return theme.path.stem
    return said


def _pair_name(pair: OlderPair, shipped: AppearanceCatalog, is_own: Callable[[Path], bool]) -> str:
    """The name of the user document a pair becomes: after both themes, or after the one they share."""
    settings, widgets = pair.settings, pair.widgets
    title, link = _title(settings, shipped), widgets.theme.linked_settings_theme_id
    base = plain_name(title)
    if widgets.theme_id == OLDER_CUSTOM_ID:                 # it kept the link of the theme it was made from
        origin = base if link in (None, settings.theme_id) else plain_name(Path(link.removeprefix("file:")).stem)
        return f"{base} (edited)" if origin.casefold() == base.casefold() else f"{base} + {origin} (edited)"
    cards = plain_name(_title(widgets, shipped))
    theirs = _shipped_named(shipped, title) is not None
    if cards.casefold() != base.casefold() and (theirs or link != settings.theme_id):
        return f"{base} + {cards}"
    if not theirs:
        return title
    edited = any(half.path is not None and is_own(half.path) for half in (settings, widgets))
    return f"{base} ({'edited' if edited else 'earlier look'})"


def _with_halves_from_documents(pair: OlderPair, selection: OlderSelection, work: "_Conversion") -> tuple[OlderPair, str]:
    """(``pair`` with each half no file here holds taken from the document its theme became, or from the shipped one of
    its name, because that is what the user last saw; the older ID of a half nothing here has, or "")."""
    def half(theme_id: str, side: int) -> OlderTheme | None:
        entry = _shipped_named(work.shipped, older_id_name(theme_id))
        document = work.files.document(theme_id) or (entry and entry.theme)
        return OlderTheme(theme_id, project_appearance(document)[side]) if document else None

    missing = ""
    became = work.files.documents.get(selection.settings_id) if pair.settings_fault else None
    if became and selection.keep_synced and any(document == became and not theme_id.startswith("file:")
                                                for theme_id, document in work.files.documents.items()):
        partner = half(selection.settings_id, 1)           # its partner is with it, in a folder this build does not see
        pair = replace(pair, widgets=partner, widgets_fault="") if partner else pair
    if pair.settings_fault:
        found = half(selection.settings_id, 0)
        pair, missing = (replace(pair, settings=found), "") if found else (pair, selection.settings_id)
    if pair.widgets_fault and selection.widget_id != OLDER_CUSTOM_ID:
        found = (half(selection.settings_id, 1) if selection.keep_synced else None) or half(selection.widget_id, 1)
        pair, missing = (replace(pair, widgets=found), missing) if found else (pair, missing or selection.widget_id)
    return pair, missing if is_older_theme_id(missing) else ""


def _unopened(selection: OlderSelection, pair: OlderPair, roots: Sequence[OlderThemes]) -> list[str]:
    """Files the system would not open that may be what was chosen: one of that name in a folder that comes before the
    found one, and any Widget file while the partner is not certain (only the file says whose partner it is)."""
    name = selection.settings_id.removeprefix("file:")
    stem = strip_material_tag(Path(name).stem).casefold()
    found = []
    for themes in roots:
        if pair.settings.path in themes.settings_paths and not pair.settings_loose:
            break
        found += [path for path in themes.settings_paths if path in themes.blocked and (
            path.name == name or pair.settings_loose and strip_material_tag(path.stem).casefold() == stem)]
    for themes in roots:
        shut = themes.unopened_widgets
        if pair.widgets.path in themes.widget_paths and not pair.widgets_loose:
            break
        found += [path for path in shut if pair.widgets_loose or pair.widgets.path is not None
                  and path.name == pair.widgets.path.name]
    faults = {path: fault for themes in roots for path, fault in themes.faults.items()}
    return list(dict.fromkeys(faults[path] for path in found))


# One start's work -----------------------------------------------------------------------------------------------------

class _Conversion:
    """The older themes, the shipped documents, and what this start makes of them."""

    def __init__(self, files: OlderFiles, folders: AppearanceFolders) -> None:
        self.files, self.folder = files, folders.user
        self.roots = [OlderThemes(folder) for folder in files.roots]
        self.shipped = _shipped_catalog(folders)
        #: User documents to write, each with the pair it must draw.
        self.documents: dict[str, tuple[AppearanceTheme, OlderPair]] = {}
        #: Older theme ID -> document ID, earlier starts' included; ``made`` are this start's.
        self.made: dict[str, str] = {}
        #: Files that wait for another one, which may be their partner.
        self.left: set[Path] = set()
        self.notes: list[str] = list(files.notes)

    def document_of(self, pair: OlderPair) -> AppearanceTheme:
        """The shipped document that draws ``pair``, or a user document that does, planned to be written."""
        for theme_id in dict.fromkeys((pair.settings.shipped_id, pair.widgets.shipped_id)):
            entry = self.shipped.entry_by_id(theme_id)
            if entry is not None and _draws(entry.theme, pair):
                return entry.theme
        if _draws(BUILTIN_APPEARANCE, pair):
            return BUILTIN_APPEARANCE
        made = placed_document(user_document(appearance_from_projections(
            pair.settings.theme, pair.widgets.theme, name=_pair_name(pair, self.shipped, self.files.is_own))), self.folder)
        self.documents.setdefault(made.theme_id, (made, pair))
        return made

    # The user's files ---------------------------------------------------------------------------------------------------

    def read_new_files(self) -> None:
        """A document for every file of the user's own no earlier start has read. A lone one gets the default theme's
        other half; one whose partner may be a file that cannot be opened now waits for that file."""
        if not self.files.new:
            return
        paired = set()
        for themes in self.roots:
            for path in themes.settings_paths:
                if path in self.files.new:
                    paired.update(self._read_settings_file(themes, path))
        for themes in self.roots:
            for path in themes.widget_paths:
                if path in self.files.new and path not in paired:
                    self._read_widget_file(themes, path)
        self.notes += [f"{path.name} waits for a file that cannot be opened now" for path in sorted(self.left)]
        for themes in self.roots:
            self.left.update(themes.blocked & self.files.new)
            self.notes += [f"{fault} (kept in the backup)" for path, fault in themes.faults.items()
                           if path in self.files.new and path not in themes.blocked]

    def _halves(self) -> tuple[OlderTheme, OlderTheme]:
        default = self.shipped.entry_by_id(shipped_appearance_id(older_id_name(OLDER_DEFAULT_SETTINGS_ID))).theme
        return tuple(OlderTheme(default.theme_id, half) for half in project_appearance(default))

    def _shut_widgets(self, partner_of: str) -> bool:
        """Whether a Widget file nobody can read now may be the partner of ``partner_of``: every one may, except where
        its name says it is another theme's that is here."""
        stem = strip_material_tag(Path(partner_of).stem).casefold()
        others = {strip_material_tag(path.stem).casefold() for themes in self.roots for path in themes.settings_paths}
        return any(name == stem or name not in others for themes in self.roots
                   for name in (strip_material_tag(path.stem).casefold() for path in themes.unopened_widgets))

    def _read_settings_file(self, themes: OlderThemes, path: Path) -> set[Path]:
        theme = themes.settings_theme(path)
        if theme is None:
            return set()
        partner = next(filter(None, (each.linked_widget(theme.theme_id) for each in (themes, *self.roots))), None)
        if partner is None and self._shut_widgets(path.name):
            self.left.add(path)
            return set()
        document = self.document_of(OlderPair(theme, partner or self._halves()[1])).theme_id
        self.made.setdefault(theme.theme_id, document)
        if partner is None:
            return set()
        if self.files.is_own(partner.path):
            self.made.setdefault(partner.theme_id, document)
        return {partner.path}

    def _read_widget_file(self, themes: OlderThemes, path: Path) -> None:
        widget = themes.widget_file(path)
        if widget is None:
            return
        name = (widget.theme.linked_settings_theme_id or "").removeprefix("file:")
        holders = [(each, file) for each in (themes, *self.roots) for file in each.settings_paths if file.name == name]
        theme = next(filter(None, (each.settings_theme(file) for each, file in holders)), None)
        if theme is None and any(file in each.blocked for each, file in holders):
            self.left.add(path)
            return
        document = self.document_of(OlderPair(theme or self._halves()[0], widget)).theme_id
        self.made.setdefault(widget.theme_id, document)
        if theme is not None and self.files.is_own(theme.path):
            self.made.setdefault(theme.theme_id, document)

    # The profile's choice -------------------------------------------------------------------------------------------------

    def became(self, theme_id: str) -> str:
        """The document an older theme became, or "" while nothing here has it."""
        if theme_id in (OLDER_BUILTIN_SETTINGS_ID, DEFAULT_DARK_WIDGET_THEME_ID):
            return BUILTIN_APPEARANCE.theme_id
        if theme_id in self.made or self.files.document(theme_id) is not None:
            return self.made.get(theme_id) or self.files.documents[theme_id]
        widget = next(filter(None, (themes.widget_by_id(theme_id) for themes in self.roots)), None)
        if theme_id.startswith("file:"):
            shut = any(path.name == theme_id.removeprefix("file:") for path in self.files.unopened)
        else:
            shut = widget is None and any(themes.unopened_widgets for themes in self.roots)
        entry = None if shut else _shipped_named(self.shipped, widget.path.stem if widget else older_id_name(theme_id))
        return "" if entry is None else entry.theme_id

    def favourite(self, theme_id: str) -> str:
        """The document an older favourite became, or the older ID itself while its file is not here."""
        found = self.became(theme_id) if is_older_theme_id(theme_id) else theme_id
        if not found:
            self.notes.append(f"the favourite {theme_id!r} waits until its file is here")
        return found or theme_id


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
        if not target.is_file() or patiently(target.read_bytes) != data:
            _write_and_check(target, lambda: atomic_write_bytes(target, data, durable=True),
                             lambda: patiently(target.read_bytes) == data)
    return folder_name


def _backup_files(files: OlderFiles, paths: Sequence[Path], needed: Sequence[Path], notes: list[str]) -> dict[str, bytes]:
    """The backup's files by name: this build's folder as it is, and from another what the first does not hold. One of
    ``needed`` that cannot be read stops the conversion."""
    content: dict[str, bytes] = {}
    for number, root in enumerate(files.roots):
        for path in sorted({path for path in (*paths, *needed) if path.is_relative_to(root)}):
            try:
                data = patiently(path.read_bytes)
            except OSError as exc:
                if path in needed:
                    raise
                notes.append(f"{path.name} could not be opened, so it stays where it is and is not in the backup: {exc}")
                continue
            name = path.relative_to(root).as_posix()
            if content.get(name) != data:
                content[name if number == 0 else f"other-root-{number}/{name}"] = data
    return content


# The two entry points -------------------------------------------------------------------------------------------------

def _shipped_catalog(folders: AppearanceFolders) -> AppearanceCatalog:
    return build_appearance_catalog(AppearanceFolders(folders.shipped))


def _require_folders(shipped: AppearanceCatalog, folders: AppearanceFolders) -> None:
    if folders.user is None:
        raise OSError("this profile has no folder for the user's own themes")
    if shipped.entry_by_id(shipped_appearance_id(older_id_name(OLDER_DEFAULT_SETTINGS_ID))) is None:
        raise OSError(f"the shipped Appearance Themes are not in {folders.shipped}")


def _write_documents(documents: Mapping[str, tuple[AppearanceTheme, OlderPair]], folder: Path) -> None:
    for document, pair in documents.values():
        if not _draws(load_appearance_file(save_user_document(document, folder)), pair):
            raise ValueError(f"the document made for {document.name!r} does not draw what the older pair drew")


def _root(selected_id: str, favourites, conversion: str, custom: str = "") -> dict[str, Any]:
    return {"selected_id": selected_id, "custom": custom, "favourites": list(dict.fromkeys(favourites)),
            "conversion": conversion}


def pending_root() -> dict[str, Any]:
    """What a profile holds while its conversion waits."""
    return _root("", (), CONVERSION_WAITS)


def convert_older_themes(*, ui: Any, widget_theme: Any, stored: Mapping[str, Any] | None, profile_dir: Path,
                         folders: AppearanceFolders) -> ConversionReport | None:
    """What one start has to do for a profile: its older choice, once, and the theme files no start has read.

    None when there is nothing, which costs a folder listing. ``stored`` is the profile's ``appearance`` root, if it has
    one: its ``conversion`` says whether the older choice still waits as a whole, and an older ID in it what of that
    choice waits for a file. A theme the user chose since then stays chosen. Raises :class:`ConversionHeld` when any step
    fails.
    """
    selection, values = OlderSelection.read(ui, widget_theme), stored or {}
    whole = has_older_choice(ui, widget_theme) if stored is None else values.get("conversion") == CONVERSION_WAITS
    selected, favourites = str(values.get("selected_id") or ""), list(values.get("favourites") or ())
    remembered = [theme_id for theme_id in (selected, *favourites) if is_older_theme_id(theme_id)]
    chosen = "" if is_older_theme_id(selected) else selected
    document, pair, takes = None, None, False
    try:
        files = OlderFiles(folders)
        files.look()
        if not (whole or files.new or any(map(files.is_here, remembered))):
            files.remember({})
            for note in files.notes:
                logger.warning("[APPEARANCE] %s", note)
            return None
        work = _Conversion(files, folders)
        if whole:
            selection = selection or OlderSelection.read({}, {})
        if whole or selection is not None and not chosen:
            pair, missing = _with_halves_from_documents(resolve_older_pair_in(selection, work.roots), selection, work)
            document = appearance_from_projections(pair.settings.theme, pair.widgets.theme, theme_id="held",
                                                   name=_pair_name(pair, AppearanceCatalog(()), files.is_own))
            shut = _unopened(selection, pair, work.roots) if not chosen or selection.custom is not None else []
            if shut and whole:
                raise OSError("; ".join(filter(None, (pair.fault, *shut))))
            takes = whole or not shut                      # what can be taken up is decided below, by what is here now
        _require_folders(work.shipped, folders)
        work.read_new_files()
        takes = takes and (whole or bool(work.became(selected)))
        root, name = None, ""
        if takes:
            root, name = _choice(work, selection, pair, missing, chosen, values)
        elif any(map(work.became, remembered)):
            # A choice whose older settings are gone is the document its file became.
            root = _root(work.favourite(selected) if selection is None else selected, map(work.favourite, favourites),
                         values["conversion"], values.get("custom") or "")
        if takes:
            older = {key: thaw(ui[key]) for key in OLDER_SETTINGS_KEYS if isinstance(ui, Mapping) and key in ui}
            halves = [half.path for half in (pair.settings, pair.widgets) if half.path is not None]
            root["conversion"] = _write_backup(profile_dir, {"ui": older, OLDER_WIDGET_ROOT: thaw(widget_theme)},
                                               _backup_files(files, files.own(), halves, work.notes))
        elif files.new:
            _write_backup(profile_dir, {}, _backup_files(files, sorted(files.new), (), work.notes))
        _write_documents(work.documents, folders.user)
        files.remember(work.made, work.left)
    except (OSError, TypeError, ValueError) as exc:
        raise ConversionHeld(str(exc), document) from exc
    waits = root is not None and is_older_theme_id(root["selected_id"])
    return ConversionReport(
        root=root, selected_name=name, lost=pair.fault if takes and not chosen and not waits else "",
        carried=takes and not chosen and not waits, saved=tuple(made for made, _pair in work.documents.values()),
        notes=(*([pair.fault] if takes and pair.fault else ()), *work.notes))


def _choice(work: _Conversion, selection: OlderSelection, pair: OlderPair, missing: str, chosen: str,
            values: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    """(the root the older choice becomes, the selected theme's name). A choice that ``missing`` keeps from being whole
    is remembered by that older ID, with the look without it as the working copy."""
    custom = str(values.get("custom") or "")
    if chosen:
        selected, name = chosen, chosen
    elif missing:
        look = appearance_from_projections(pair.settings.theme, pair.widgets.theme, theme_id=CUSTOM_APPEARANCE_ID,
                                           name=_pair_name(pair, work.shipped, work.files.is_own))
        selected, name = missing, look.name
        custom = "" if _draws(BUILTIN_APPEARANCE, pair) else appearance_to_text(look)
    else:
        document = work.document_of(pair)
        selected, name = document.theme_id, document.name
        custom = ""                                        # at most the look that stood in for it until now
    if selection.custom is not None and not (missing and selection.widget_id == OLDER_CUSTOM_ID and not chosen):
        try:
            work.document_of(OlderPair(pair.settings, older_custom(selection.custom)))
        except (TypeError, ValueError) as exc:
            work.notes.append(f"the stored Custom Widget theme cannot be read: {exc}")
    older = (*selection.favourites.get("settings", ()), *selection.favourites.get("widgets", ()))
    favourites = (*(values.get("favourites") or ()), *(older if values.get("conversion", "") == CONVERSION_WAITS else ()))
    return _root(selected, map(work.favourite, favourites), "", custom), name


def convert_snapshot(*, ui: Any, widget_theme: Any, folders: AppearanceFolders, write: bool = True) -> ConversionReport:
    """The same for an imported older snapshot: its file is its own backup, and its themes are this machine's files.
    ``write=False`` says what it would become and writes nothing."""
    selection = OlderSelection.read(ui, widget_theme)
    if selection is None:
        raise ConversionHeld("the snapshot holds no older theme", None)
    try:
        files = OlderFiles(folders)
        files.look()
        work = _Conversion(files, folders)
        pair = resolve_older_pair_in(selection, work.roots)
        shut = _unopened(selection, pair, work.roots)
        if pair.fault or shut:                             # here the theme in use stays; nothing has to be made up
            raise ValueError("; ".join(filter(None, (pair.fault, *shut))))
        _require_folders(work.shipped, folders)
        root, name = _choice(work, selection, pair, "", "", {})
        if write:
            _write_documents(work.documents, folders.user)
    except (OSError, TypeError, ValueError) as exc:
        raise ConversionHeld(str(exc), None) from exc
    return ConversionReport(root={**root, "conversion": "new"}, selected_name=name,
                            saved=tuple(made for made, _pair in work.documents.values()), notes=tuple(work.notes))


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


def convert_profile(settings, *, ui: Any, widget_theme: Any, stored: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The root ``settings`` must store, or None to leave it as it is. While the older choice waits as a whole that is a
    waiting root, so defaults cannot put a theme the user never chose in its place; it never takes the place of a
    conversion another process has finished."""
    path = settings.get_storage_path()
    waits = has_older_choice(ui, widget_theme) if stored is None else stored.get("conversion") == CONVERSION_WAITS
    try:
        report = convert_older_themes(ui=ui, widget_theme=widget_theme, stored=stored, profile_dir=path.parent,
                                      folders=appearance_folders(settings))
    except ConversionHeld as held:
        if not waits:
            logger.warning("[APPEARANCE] New theme files are converted at a later start: %s", held)
            return None
        finished = _finished_elsewhere(settings)
        if finished is not None:
            logger.info("[APPEARANCE] Another start of this profile converted its themes first; this one follows (%s)", held)
            return finished
        _outcomes[path] = held
        logger.warning("[APPEARANCE] The older themes stay selected and are converted later: %s", held)
        return thaw(stored) if stored else pending_root()
    if report is None:
        return None
    _outcomes[path] = report
    logger.info("[APPEARANCE] Converted older themes: saved=%s%s", [document.name for document in report.saved],
                "" if report.root is None else f" selected={report.root['selected_id']} ({report.selected_name}) "
                                               f"backup={report.root['conversion']}")
    for note in report.notes:
        logger.warning("[APPEARANCE] While converting the older themes: %s", note)
    return None if report.root is None else dict(report.root)


__all__ = [
    "ConversionHeld", "ConversionReport", "conversion_outcome", "convert_older_themes", "convert_profile",
    "convert_snapshot", "document_is_here", "pending_root", "placed_document", "save_user_document", "user_document",
]
