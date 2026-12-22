"""Which older theme files a start has to read: the folder listing against what earlier starts have read.

The conversion (``ui/appearance_conversion.py``) asks this at every start. The older files can appear at any time: an
installed build never sees a checkout's folder, a file can be locked, a user can copy one in. So nothing is ever
"finished"; a start lists the folders (names, sizes, times), compares them with the ledger and reads only what the
ledger does not know. With nothing new that is one listing and one small file, and no theme file is opened.

**The ledger** (``state/older_themes.json`` in the data root, which the saver and the Dashboard share like the user's
themes) says for every older file its size, its time and which file it was, and for every older theme the document it
became. It is a record of work done, not a setting: lost or unreadable, the work is done again and gives the same
documents under the same names.

**Which file it is** is its name and its content together (:func:`file_mark`). ``themes/shipped-older-themes.txt`` holds
that mark for every older theme file SRPSS ever shipped, so a file its user changed, copied or renamed is told from an
old copy of a shipped one. ``tools/generate_appearance_themes.py`` keeps the list.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from functools import cached_property
import hashlib
import json
import os
from pathlib import Path
import time

from core.logging.logger import get_logger
from core.utils.atomic_files import atomic_write_bytes
from ui.appearance_catalog import AppearanceFolders, appearance_filename
from ui.appearance_older_themes import (
    OLDER_THEME_SUFFIXES, is_canonical_file, means_theme, older_id_name, shipped_appearance_id,
)
from ui.appearance_theme import AppearanceTheme, load_appearance_file
from ui.settings_theme_paths import theme_directories_of_every_build

logger = get_logger(__name__)

SHIPPED_OLDER_THEMES = "shipped-older-themes.txt"
LEDGER = Path("state") / "older_themes.json"
_LEDGER_VERSION = 1
#: A virus scanner or a sync client holds a new file for a moment; this long is waited for it.
_BUSY_TRIES, _BUSY_WAIT_S = 5, 0.02


def patiently(act: Callable):
    """``act()``, tried again for a moment while the system says "Permission denied"."""
    for _attempt in range(_BUSY_TRIES - 1):
        try:
            return act()
        except PermissionError:
            time.sleep(_BUSY_WAIT_S)
    return act()


def file_mark(relative: str, data: bytes) -> str:
    """Which older file this is: its name in the theme folder and its content, whatever its line ends."""
    held = relative.encode("utf-8") + b"\0" + data.replace(b"\r\n", b"\n")
    return hashlib.sha256(held).hexdigest()[:12]


def list_older_files(root: Path) -> dict[str, list[int]]:
    """Relative name -> [size, time] of one theme folder's older files. Opens none of them."""
    found = {}
    for folder, suffix in OLDER_THEME_SUFFIXES.items():
        try:
            entries = list(os.scandir(Path(root) / folder))
        except (FileNotFoundError, NotADirectoryError):
            continue
        for entry in entries:
            if entry.name.lower().endswith(suffix) and not is_canonical_file(entry.name) and entry.is_file():
                held = entry.stat()
                found[f"{folder}/{entry.name}" if folder else entry.name] = [held.st_size, held.st_mtime_ns]
    return found


def read_shipped_marks(root: Path) -> frozenset[str]:
    """The marks one theme folder's list holds; none when it has no list."""
    try:
        return frozenset((Path(root) / SHIPPED_OLDER_THEMES).read_text(encoding="utf-8").split())
    except FileNotFoundError:
        return frozenset()


class OlderFiles:
    """One start's view of every older theme folder. Making it lists them; :meth:`look` opens what is new."""

    def __init__(self, folders: AppearanceFolders) -> None:
        self.shipped_folder, self._user_folder = folders.shipped, folders.user
        self.roots = theme_directories_of_every_build(folders.shipped) or (folders.shipped,)
        self._ledger = None if folders.user is None else folders.user.parent / LEDGER
        held = self._read_ledger()
        #: Root -> relative name -> [size, time, mark]; the mark is "" while the file could not be opened.
        self._seen: dict[str, dict[str, list]] = held["files"]
        #: Older theme ID -> the document it became.
        self.documents: dict[str, str] = held["documents"]
        self._listed = {root: list_older_files(root) for root in self.roots}
        self._unseen = [(root, name) for root, files in self._listed.items() for name, stat in files.items()
                        if (seen := self._seen.get(str(root), {}).get(name)) is None or seen[:2] != stat or not seen[2]]
        self._marks: dict[Path, str] = {}
        self._documents_read: dict[str, AppearanceTheme | None] = {}
        #: Files the system would not open now, and why. They stay unknown to the ledger, so every start asks again.
        self.unopened: dict[Path, str] = {}
        #: The user's own files (nothing SRPSS shipped) no earlier start has read.
        self.new: set[Path] = set()
        #: What to say once: a file that could not be opened for the first time.
        self.notes: list[str] = []
        self._changed = False

    def _read_ledger(self) -> dict[str, dict]:
        empty: dict[str, dict] = {"files": {}, "documents": {}}
        if self._ledger is None:
            return empty
        try:
            held = json.loads(patiently(lambda: self._ledger.read_text(encoding="utf-8")))
            files = {root: {name: [int(size), int(when), str(mark)] for name, (size, when, mark) in named.items()}
                     for root, named in held["files"].items()}
            if held["version"] == _LEDGER_VERSION:
                return {"files": files, "documents": {str(key): str(value) for key, value in held["documents"].items()}}
        except FileNotFoundError:
            pass
        except (AttributeError, KeyError, RecursionError, TypeError, ValueError) as exc:
            logger.warning("[APPEARANCE] %s cannot be read, so the older theme files are read again: %s", self._ledger, exc)
        return empty

    def _read_unseen(self) -> dict[Path, bytes | OSError]:
        """Every file the ledger does not know, or why it does not open. The ones refused for the first time are asked
        for again for a moment, together: a hundred of them cost no longer than one."""
        found: dict[Path, bytes | OSError] = {}
        asked = self._unseen
        for attempt in range(_BUSY_TRIES):
            for root, name in asked:
                try:
                    found[root / name] = (root / name).read_bytes()
                except FileNotFoundError:
                    found.pop(root / name, None)
                except OSError as exc:
                    found[root / name] = exc
            asked = [(root, name) for root, name in asked if isinstance(found.get(root / name), PermissionError)
                     and name not in self._seen.get(str(root), {})]
            if not asked:
                break
            if attempt < _BUSY_TRIES - 1:
                time.sleep(_BUSY_WAIT_S)
        return found

    def look(self) -> None:
        """Open every file the ledger does not know and find out which it is."""
        if not self._unseen:
            return
        known = {mark for files in self._seen.values() for _size, _when, mark in files.values()}
        read = self._read_unseen()
        for root, name in self._unseen:
            path, seen = root / name, self._seen.get(str(root), {}).get(name)
            data = read.get(path)
            if data is None:
                continue
            if isinstance(data, OSError):
                self.unopened[path] = f"{path.name}: {data}"
                self._marks[path] = ""
                if seen is None or seen[2]:
                    self._changed = True
                    self.notes.append(f"{path.name} could not be opened, so it stays where it is until it can: {data}")
                continue
            self._changed = True
            self._marks[path] = mark = file_mark(name, data)
            if mark not in known:
                known.add(mark)
                if self._is_own(name, mark):
                    self.new.add(path)

    def mark_of(self, path: Path) -> str:
        """The mark of a listed file, from this start or an earlier one ("" when it could not be opened)."""
        if path in self._marks:
            return self._marks[path]
        for root in self.roots:
            if path.is_relative_to(root):
                seen = self._seen.get(str(root), {}).get(path.relative_to(root).as_posix())
                if seen is not None:
                    return seen[2]
        return ""

    @cached_property
    def shipped_marks(self) -> frozenset[str]:
        """Every folder's list counts: another build may ship files this one has never heard of."""
        own = read_shipped_marks(self.shipped_folder)
        if not own:
            raise FileNotFoundError(f"{SHIPPED_OLDER_THEMES} is not in {self.shipped_folder}")
        return own.union(*map(read_shipped_marks, self.roots))

    def _is_own(self, name: str, mark: str) -> bool:
        """Not a file SRPSS shipped; or one whose theme ships no more, which only the file still holds."""
        if mark not in self.shipped_marks:
            return True
        document = appearance_filename(shipped_appearance_id(Path(name).stem))
        return document is None or not (self.shipped_folder / document).is_file()

    def is_own(self, path: Path) -> bool:
        """Whether this file is the user's own (:meth:`_is_own`); one that could not be opened may be."""
        return self._is_own(path.name, mark) if (mark := self.mark_of(path)) else True

    def own(self) -> list[Path]:
        """Every file of the user's own that can be opened, in the order of the folders."""
        return [root / name for root, files in self._listed.items() for name in files
                if self.mark_of(root / name) and self.is_own(root / name)]

    def document(self, theme_id: str) -> AppearanceTheme | None:
        """The document an older theme became, unless its user deleted it since or nobody can read it now."""
        if theme_id not in self.documents:
            return None
        if theme_id not in self._documents_read:
            self._documents_read[theme_id], name = None, appearance_filename(self.documents[theme_id])
            for folder in (self._user_folder, self.shipped_folder):
                if name is not None and folder is not None:
                    path = folder / name
                    try:
                        self._documents_read[theme_id] = patiently(lambda: load_appearance_file(path))
                        break
                    except FileNotFoundError:
                        continue
                    except ValueError as exc:
                        logger.warning("[APPEARANCE] %s, which an older theme became, cannot be read: %s", path, exc)
        return self._documents_read[theme_id]

    def is_here(self, theme_id: str) -> bool:
        """Whether an older ID a profile remembers can be taken up: the theme has its document (another product's start
        may have made it, from a folder this build does not see), or a shipped theme's file of that name is listed."""
        name = older_id_name(theme_id)
        return self.document(theme_id) is not None or any(
            means_theme(name, path.stem) and self.mark_of(path) and not self.is_own(path)
            for path in (root / each for root, files in self._listed.items() for each in files))

    def remember(self, documents: Mapping[str, str], left: Iterable[Path] = ()) -> None:
        """Write down what this start has read. ``left`` are files that wait for another one: they stay unknown. A
        record that cannot be written holds nothing up: the next start reads the same files and finds their documents."""
        if self._ledger is None or not (self._changed or documents.items() - self.documents.items()):
            return
        waiting = {self.mark_of(path) for path in left} - {""}          # the same file in another folder waits too
        self.documents.update(documents)
        held = self._read_ledger()                          # the other product may have written since
        for root, files in self._listed.items():
            held["files"][str(root)] = {name: [*stat, mark] for name, stat in files.items()
                                        if (mark := self.mark_of(root / name)) not in waiting
                                        and (mark or root / name in self.unopened)}
        held["documents"].update(self.documents)
        text = json.dumps({"version": _LEDGER_VERSION, **held}, ensure_ascii=False, separators=(",", ":"))
        try:
            patiently(lambda: atomic_write_bytes(self._ledger, text.encode("utf-8"), durable=True))
        except OSError as exc:
            logger.warning("[APPEARANCE] %s cannot be written, so the next start reads the same files again: %s",
                           self._ledger, exc)


__all__ = [
    "LEDGER", "SHIPPED_OLDER_THEMES", "OlderFiles", "file_mark", "list_older_files", "patiently", "read_shipped_marks",
]
