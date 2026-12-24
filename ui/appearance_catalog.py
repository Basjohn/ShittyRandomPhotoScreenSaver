"""The one catalogue of Appearance Themes: the compiled Default Dark, the shipped documents, the user's own.

Two folders. The shipped documents live in the theme root (``ui/settings_theme_paths.py``) and every install replaces
them. The user's own live in ``storage_paths.get_user_themes_dir`` and no install touches them; ``set_aside/`` in it
holds the versions their owner replaced (``ui/appearance_user_files.py``), which resolve by ID but are listed only while
they are the choice. The compiled Default Dark is always entry zero and is never read from a file, so there is a theme
with no file at all.

**IDs.** ``builtin:default-dark``; ``srpss:<name>``, which holds no material, so a shipped theme that moves to another
material keeps its ID; ``user:<hash>`` of the document's own content. ``custom`` is the working copy, which lives in
settings (``ui/appearance_selection.py``) and is never a file. A file is named after its ID
(:func:`appearance_filename`), so the selected document is found without reading the others. Where two files claim one
ID the shipped folder wins, then the file named after it; the other is an issue with its reason, never a silent loss.

**Reading (plan 13.2t).** Startup and a Settings open read one file. The rest is read once, by whichever comes first:
``complete_appearance_catalog_step`` (the dialog's idle queue, a few files a slice) or the first reader
(``get_current_appearance_catalog`` finishes it, so no reader sees a part). The catalogue leaves with its dialog
(``release_appearance_catalog``): its thousands of objects would otherwise be rescanned by every full collection.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from os import PathLike
from pathlib import Path
import re
import time

from ui.appearance_projection import appearance_from_projections
from ui.appearance_theme import APPEARANCE_FILE_EXTENSION, AppearanceTheme, ThemeFileError, load_appearance_file
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

BUILTIN_APPEARANCE_ID = "builtin:default-dark"
CUSTOM_APPEARANCE_ID = "custom"
SHIPPED_ID_PREFIX = "srpss:"
USER_ID_PREFIX = "user:"
#: Beside the user's own themes: the versions a save replaced.
SET_ASIDE_FOLDER = "set_aside"
#: How long one idle completion slice may read files for (at least one file a slice).
CATALOG_SLICE_BUDGET_S = 0.025

_FILE_ID_RE = re.compile(r"(?:srpss|user):([a-z0-9]+(?:-[a-z0-9]+)*)")
_TAGS_RE = re.compile(r"(?:\s*\[[^\]]*\])+\s*$")

BUILTIN_APPEARANCE = appearance_from_projections(
    DEFAULT_DARK_SETTINGS_THEME, DEFAULT_DARK_WIDGET_THEME, theme_id=BUILTIN_APPEARANCE_ID)


def appearance_filename(theme_id: str) -> str | None:
    """The file a document of this ID is saved in, or None for an ID that names no file."""
    match = _FILE_ID_RE.fullmatch(str(theme_id))
    return f"{match.group(1)}{APPEARANCE_FILE_EXTENSION}" if match else None


def user_appearance_file(folder: Path, theme_id: str) -> Path:
    """Where a user document of this ID is: listed, or else set aside."""
    name = appearance_filename(theme_id)
    if name is None:
        raise ValueError(f"{theme_id!r} names no theme file")
    aside = Path(folder) / SET_ASIDE_FOLDER / name
    return aside if aside.is_file() and not (Path(folder) / name).is_file() else Path(folder) / name


def plain_name(name: str) -> str:
    """A theme's name without its trailing tags: ``Pearl Blush [Three-Tone] [Glass]`` is ``Pearl Blush``."""
    return _TAGS_RE.sub("", str(name).strip()).strip() or str(name).strip()


def shipped_appearance_id(name: str) -> str:
    """The ID of the shipped theme called ``name``: a theme's name or an older file's stem, whatever its tags."""
    return SHIPPED_ID_PREFIX + re.sub(r"[^a-z0-9]+", "-", plain_name(name).casefold()).strip("-")


@dataclass(frozen=True, slots=True)
class AppearanceFolders:
    shipped: Path
    user: Path | None = None


def appearance_folders(settings, themes_directory: str | PathLike[str] | None = None) -> AppearanceFolders:
    """The two folders of the profile ``settings`` belongs to. A settings double with no profile has no user folder."""
    from core.settings.storage_paths import get_user_themes_dir
    from ui.settings_theme_paths import resolve_settings_themes_directory

    root, name = getattr(settings, "get_storage_root", None), getattr(settings, "get_application_name", None)
    user = get_user_themes_dir(root() or name()) if callable(root) and callable(name) else None
    return AppearanceFolders(resolve_settings_themes_directory(themes_directory), user)


@dataclass(frozen=True, slots=True)
class AppearanceEntry:
    """One selectable, whole document."""

    theme: AppearanceTheme
    source_path: Path | None = None
    user_owned: bool = False

    @property
    def theme_id(self) -> str:
        return self.theme.theme_id

    @property
    def name(self) -> str:
        return self.theme.name

    @property
    def is_builtin(self) -> bool:
        return self.theme.theme_id == BUILTIN_APPEARANCE_ID


@dataclass(frozen=True, slots=True)
class AppearanceIssue:
    """One file that is not selectable, and why."""

    source_path: Path
    error: str


@dataclass(frozen=True, slots=True)
class AppearanceCatalog:
    entries: tuple[AppearanceEntry, ...]
    issues: tuple[AppearanceIssue, ...] = ()
    #: The user's documents that resolve but are not listed: versions a save replaced.
    set_aside: tuple[AppearanceEntry, ...] = ()
    #: One opening of the folders. The complete catalogue carries the session of the part it replaces, so a dialog
    #: releases what grew out of its own opening and never a newer dialog's.
    session: object = field(default_factory=object, compare=False, repr=False)

    def entry_by_id(self, theme_id: str) -> AppearanceEntry | None:
        return next((entry for entry in (*self.entries, *self.set_aside) if entry.theme_id == theme_id), None)


_BUILTIN_ENTRY = AppearanceEntry(BUILTIN_APPEARANCE)


def discover_appearance_files(directory: str | PathLike[str] | None) -> tuple[Path, ...]:
    """The documents of one folder in name order, unread. A folder that is not there holds none."""
    if directory is None or not Path(directory).is_dir():
        return ()
    return tuple(sorted((path for path in Path(directory).iterdir()
                         if path.suffix.lower() == APPEARANCE_FILE_EXTENSION and path.is_file()),
                        key=lambda path: (path.name.casefold(), path.name)))


def _read(path: Path, user_owned: bool) -> AppearanceEntry | AppearanceIssue:
    from ui.appearance_active import get_active_appearance

    try:
        theme = load_appearance_file(path)
    except (OSError, TypeError, ValueError) as exc:
        return AppearanceIssue(path, str(exc))
    if appearance_filename(theme.theme_id) is None:
        return AppearanceIssue(path, f"theme.theme_id: {theme.theme_id!r} is not an ID a file can have")
    # The active document read again is that document: whoever holds its projections then holds no second copy.
    active = get_active_appearance()
    return AppearanceEntry(active if theme == active else theme, path, user_owned)


def _in_list_order(entries) -> tuple[AppearanceEntry, ...]:
    """Default Dark, the user's own by name (their files are named after a hash), then what SRPSS ships."""
    return (*(entry for entry in entries if entry.is_builtin),
            *sorted((entry for entry in entries if entry.user_owned), key=lambda entry: (entry.name.casefold(), entry.theme_id)),
            *(entry for entry in entries if not entry.is_builtin and not entry.user_owned))


class _Reader:
    """Both folders, listed once and read a file at a time (each at most once)."""

    def __init__(self, folders: AppearanceFolders) -> None:
        self.files = [(path, owned) for folder, owned in ((folders.shipped, False), (folders.user, True))
                      for path in discover_appearance_files(folder)]
        self.session = object()
        self._user = folders.user
        self._set_aside: tuple[AppearanceEntry, ...] = ()
        self._read: dict[int, AppearanceEntry | AppearanceIssue] = {}
        self._next = 0

    @property
    def done(self) -> bool:
        return len(self._read) == len(self.files)

    def read(self, index: int) -> AppearanceEntry | AppearanceIssue:
        if index not in self._read:
            self._read[index] = _read(*self.files[index])
        return self._read[index]

    def read_next(self) -> None:
        while self._next in self._read:
            self._next += 1
        if self._next < len(self.files):
            self.read(self._next)

    def read_selection(self, theme_id: str) -> None:
        """Read what ``theme_id`` resolves among: the file named after it, also one set aside, or every file when that
        one is not it."""
        filename = appearance_filename(theme_id)
        if filename is None:
            return
        for index, (path, _owned) in enumerate(self.files):
            if path.name.casefold() == filename:
                found = self.read(index)
                if isinstance(found, AppearanceEntry) and found.theme_id == theme_id:
                    return
        aside = self._user / SET_ASIDE_FOLDER / filename if self._user is not None else None
        if aside is not None and aside.is_file():
            found = _read(aside, True)
            if isinstance(found, AppearanceEntry) and found.theme_id == theme_id:
                self._set_aside = (found,)
                return
        self.finish()

    def finish(self) -> None:
        while not self.done:
            self.read_next()

    def catalog(self) -> AppearanceCatalog:
        """What the files read so far hold: the compiled theme, the shipped ones in file order, the user's by name."""
        entries: list[AppearanceEntry] = [_BUILTIN_ENTRY]
        issues: list[AppearanceIssue] = []
        owners: dict[str, int] = {}
        read = sorted(self._read)

        def misnamed(index: int) -> bool:
            path, theme = self.files[index][0], self._read[index]
            return isinstance(theme, AppearanceEntry) and path.name.casefold() != appearance_filename(theme.theme_id)

        for index in sorted(read, key=lambda index: (self.files[index][1], misnamed(index), index)):
            found = self._read[index]
            if isinstance(found, AppearanceEntry):
                owners.setdefault(found.theme_id, index)
        for index in read:
            found = self._read[index]
            if isinstance(found, AppearanceIssue):
                issues.append(found)
            elif owners[found.theme_id] == index:
                entries.append(found)
            else:
                winner = self.files[owners[found.theme_id]][0]
                issues.append(AppearanceIssue(found.source_path, f"duplicate theme ID {found.theme_id!r}: "
                                                                 f"{winner.name} has it already"))
        return AppearanceCatalog(_in_list_order(entries), tuple(issues), self._set_aside, self.session)


# The published catalogue ----------------------------------------------------------------------------------------------

_current = AppearanceCatalog((_BUILTIN_ENTRY,))
#: The published part and the reader that completes it; None once complete or no longer published.
_pending: tuple[AppearanceCatalog, _Reader] | None = None


def open_appearance_catalog(folders: AppearanceFolders, selected_id: str) -> AppearanceCatalog:
    """Publish what resolving ``selected_id`` needs, with the rest still to read."""
    global _current, _pending
    reader = _Reader(folders)
    reader.read_selection(selected_id)
    _current = reader.catalog()
    _pending = None if reader.done else (_current, reader)
    return _current


def build_appearance_catalog(folders: AppearanceFolders) -> AppearanceCatalog:
    """The whole catalogue of two folders, unpublished (tools, tests, the conversion)."""
    reader = _Reader(folders)
    reader.finish()
    return reader.catalog()


def _pending_reader() -> _Reader | None:
    return _pending[1] if _pending is not None and _pending[0] is _current else None


def _publish_completed(reader: _Reader) -> None:
    global _current, _pending
    _current, _pending = reader.catalog(), None


def complete_appearance_catalog_step() -> bool:
    """Read the published catalogue's next files for up to ``CATALOG_SLICE_BUDGET_S``; whether files remain."""
    reader = _pending_reader()
    if reader is None:
        return False
    deadline = time.perf_counter() + CATALOG_SLICE_BUDGET_S
    reader.read_next()
    while not reader.done and time.perf_counter() < deadline:
        reader.read_next()
    if reader.done:
        _publish_completed(reader)
        return False
    return True


def get_current_appearance_catalog() -> AppearanceCatalog:
    """The published catalogue, whole: one still being read at idle is finished here first."""
    reader = _pending_reader()
    if reader is not None:
        reader.finish()
        _publish_completed(reader)
    return _current


def set_current_appearance_catalog(catalog: AppearanceCatalog) -> None:
    global _current, _pending
    if not isinstance(catalog, AppearanceCatalog):
        raise TypeError("the published catalogue must be an AppearanceCatalog")
    _current, _pending = catalog, None


def admit_user_appearance(path: Path, theme: AppearanceTheme, *, set_aside: bool = False) -> None:
    """Put a user document whose file was just written or moved in the published catalogue: listed, or set aside."""
    forget_user_appearance(theme.theme_id)
    catalog = get_current_appearance_catalog()
    if any(entry.theme_id == theme.theme_id for entry in catalog.entries):
        return                                             # a shipped document has this ID already, and wins
    entry = AppearanceEntry(theme, Path(path), True)
    if set_aside:
        catalog = replace(catalog, set_aside=(*catalog.set_aside, entry))
    else:
        catalog = replace(catalog, entries=_in_list_order((*catalog.entries, entry)))
    set_current_appearance_catalog(catalog)


def forget_user_appearance(theme_id: str) -> None:
    """Take a user document out of the published catalogue."""
    catalog = get_current_appearance_catalog()
    if any(entry.user_owned and entry.theme_id == theme_id for entry in (*catalog.entries, *catalog.set_aside)):
        set_current_appearance_catalog(replace(
            catalog, entries=tuple(entry for entry in catalog.entries if not entry.user_owned or entry.theme_id != theme_id),
            set_aside=tuple(entry for entry in catalog.set_aside if entry.theme_id != theme_id)))


def release_appearance_catalog(catalog: AppearanceCatalog) -> bool:
    """Retire ``catalog`` with the dialog that opened it, keeping the compiled theme and the active one. A completion
    still pending is dropped unread. Returns whether it was released."""
    global _current, _pending
    from ui.appearance_active import get_active_appearance

    if catalog.session is not _current.session:
        return False
    active = get_active_appearance()
    listed, aside = (tuple(entry for entry in entries if entry.theme is active)
                     for entries in (_current.entries[1:], _current.set_aside))
    _current, _pending = AppearanceCatalog((_BUILTIN_ENTRY, *listed), set_aside=aside), None
    return True


__all__ = [
    "BUILTIN_APPEARANCE", "BUILTIN_APPEARANCE_ID", "CATALOG_SLICE_BUDGET_S", "CUSTOM_APPEARANCE_ID",
    "SET_ASIDE_FOLDER", "SHIPPED_ID_PREFIX", "USER_ID_PREFIX", "AppearanceCatalog", "AppearanceEntry", "AppearanceFolders",
    "AppearanceIssue", "ThemeFileError", "admit_user_appearance", "appearance_filename", "appearance_folders",
    "build_appearance_catalog", "complete_appearance_catalog_step", "discover_appearance_files",
    "forget_user_appearance", "get_current_appearance_catalog", "open_appearance_catalog", "plain_name", "release_appearance_catalog",
    "set_current_appearance_catalog", "shipped_appearance_id", "user_appearance_file",
]
