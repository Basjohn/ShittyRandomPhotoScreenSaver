"""The library's two files on the disk: whether they may be opened, their form, their copies, and how one takes another's place.

``library.db`` holds what the listener did, ``derived.db`` what can be made again. What lies in them is none of this module's
business: it gets a ``Form``, a row of steps, and knows two tables of its own, ``library`` (one row: who may read and write here)
and ``step`` (when each step was taken). Why it is so: ``Docs/Future_Work/ShittyMusicPlayer/Library_Store.md``, sections 1 and 7.

Three rules carry all of it:

* **A file is never changed into another form; another file takes its place.** It is made beside it (``library.db.next``),
  filled, checked, flushed, and then exchanged in one move of the system. Killed at any moment, the old file or the new one is
  there, whole. A new library, a new form, a copy given back and a file without its empty pages all go this one way (``_renew``).
* **What could not be read is never written over.** It goes into ``copies`` under a number, and stays there.
* **Every refusal is an answer:** a ``Fault`` with its kind for the program and a sentence for the listener, which says what
  happened, that nothing is lost where that is so, and what they can do.

Everything here waits for a disk. It is called on the store's own threads (``store.py``) and never on another.
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import re
import secrets
import shutil
import sqlite3
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from core.build_profile import is_compiled_runtime
from core.logging.logger import get_logger
from core.utils.atomic_files import replace_durable
from smp.library import names

logger = get_logger(__name__)

#: A virus scanner, an indexer or a backup holds a file for a moment. So long is waited for it before the listener hears of it.
PATIENCE_S = 3.0
#: So many copies of each kind are kept: of the weekly ones, and of those made before something big.
KEPT = 3
#: A copy each week, a file without its empty pages at most once a month.
WEEK_S, MONTH_S = 7 * 86400, 30 * 86400
#: Below this many pages (4 MB) it is not worth it to give empty ones back.
SMALL_PAGES = 1000
COPIES = "copies"

#: kind -> what the listener is told. ``{place}`` is the library's folder.
SENTENCES = {
    "network": "A library cannot be kept on a network drive: sooner or later it would be damaged there. Nothing was changed. "
               "Choose a folder on a drive of this computer for it. Now it is set to {place}.",
    "away": "The drive or folder of your library is not there: {place}. Nothing was deleted. Connect the drive and try again.",
    "open": "Your library is already open in another of our programs. Go on there, or close that one and try again.",
    "held": "Your library cannot be written just now: another program is holding its file, or {place} is write-protected. "
            "Nothing is lost. Try again in a moment.",
    "disk": "The drive with your library gave an error: {place}. Nothing was changed. Try again. If it happens again, have the "
            "drive checked.",
    "full": "The drive with your library is full or nearly full: {place}. Make some room there. What you do until then is written as "
            "soon as it fits, as long as the player runs, and adding songs has stopped.",
    "lost": "The last {need} of your changes could not be written before the player closed, and are not kept. The drive with your "
            "library was full, held by another program or not there: {place}.",
    "room": "Your library needs {need} MB of free space for a moment, and there is less: {place}. Nothing was changed. Make some "
            "room there and try again.",
    "newer": "Your library was last used by a newer version of the player, and this one cannot read it. Nothing was changed. "
             "Update this app.",
    "newer_reads": "A newer version of the player has used your library. You can look and play here, but hearts, playlists and "
                   "edits need that version. Update this app.",
    "broken": "Your library's file is damaged. It is kept as it is. You can take back one of its copies, or begin with an empty "
              "library.",
    "missing": "Your library's file is gone from {place}. You can take back one of its copies, or begin with an empty library.",
    "form": "Your library could not be made ready for this version, and stays as it was. Nothing is lost. The version before this "
            "one still opens it, and the log says what went wrong.",
    "stopped": "The player stopped some of its own work on your library because it was writing far too much. Nothing is lost, and "
               "what you do is still kept. It tries again the next time it starts.",
    "slow": "That took too long and was stopped. Nothing was changed.",
    "closed": "The player is closing its library.",
    "shut": "Your library is not open yet. Try again in a moment.",
    "copy": "This copy is damaged or not there any more, and cannot be taken back. Your library is as it was. Choose another one.",
    "other": "Another library has taken the place of the one this was meant for. Nothing was changed.",
    "failed": "That could not be done. Nothing was changed, and the log says more.",
}


class Fault(NamedTuple):
    """Why something was not done: ``kind`` is a key of ``SENTENCES`` and may be asked for, the sentence is for the listener."""
    kind: str
    sentence: str


class Refused(Exception):
    def __init__(self, what: str | Fault, place: object = "", need: int = 0) -> None:
        self.fault = what if isinstance(what, Fault) else Fault(what, SENTENCES[what].format(place=place, need=need))
        super().__init__(self.fault.kind)


_BY_CODE = {
    sqlite3.SQLITE_FULL: "full", sqlite3.SQLITE_CORRUPT: "broken", sqlite3.SQLITE_NOTADB: "broken", sqlite3.SQLITE_IOERR: "disk",
    sqlite3.SQLITE_INTERRUPT: "slow", **dict.fromkeys((sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_CANTOPEN,
                                                       sqlite3.SQLITE_READONLY, sqlite3.SQLITE_PERM, sqlite3.SQLITE_PROTOCOL), "held"),
}


#: Faults that pass by themselves or by the listener's hand, so that the same act may well succeed the next time.
PASSING = frozenset(("full", "held", "disk", "away"))


def kind_of(error: BaseException) -> str:
    """What SQLite's or the system's error means for a listener. "Held" is never "broken": a scanner looks like a closed door."""
    if isinstance(error, Refused):
        return error.fault.kind
    if isinstance(error, sqlite3.Error):
        if getattr(error, "sqlite_errorcode", 0) == sqlite3.SQLITE_READONLY_DBMOVED:
            return "disk"                               # another file lies in its place, or none: to be opened again
        return _BY_CODE.get(getattr(error, "sqlite_errorcode", 0) & 0xFF, "failed")
    if isinstance(error, OSError):
        if error.errno in (errno.ENOSPC, errno.EDQUOT) or getattr(error, "winerror", None) in (39, 112):
            return "full"
        return "held" if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS, errno.EBUSY) else "disk"
    return "failed"


def fault_of(error: BaseException, folder: Path) -> Fault:
    if isinstance(error, Refused):
        return error.fault
    kind = kind_of(error)
    if kind in ("held", "disk") and not os.path.exists(folder):
        kind = "away"
    # The type and SQLite's name of it, never its words: they may hold a title or a path.
    logger.warning("[LIBRARY] %s: %s %s", kind, type(error).__name__, getattr(error, "sqlite_errorname", ""))
    return Refused(kind, folder).fault


def _patiently(act: Callable[[], Any], seconds: float = PATIENCE_S) -> Any:
    until, wait = time.monotonic() + seconds, 0.02
    while True:
        try:
            return act()
        except (OSError, sqlite3.Error) as error:
            if kind_of(error) != "held" or time.monotonic() >= until:
                raise
        time.sleep(wait)
        wait = min(2 * wait, 0.25)


# -- Where it may lie ---------------------------------------------------------------------------------------------------

def place_of_trials() -> Path:
    """Where every library of a run from source lies until the step of ``Workspace.md#from-d-to-c`` is taken: on the hard disk,
    and where there is none (a build runner, Linux) in the system's temporary folder. That step removes this and its check."""
    disk = Path("D:/")
    return disk / "Temp/SRPSS/SMP_Library_Tests" if os.name == "nt" and disk.is_dir() else Path(tempfile.gettempdir()) / "SRPSS_library"


def refuse_a_real_place(folder: Path) -> None:
    if not is_compiled_runtime() and not folder.resolve().is_relative_to(place_of_trials().resolve()):
        raise RuntimeError(f"a run from source keeps its library under {place_of_trials()} (Workspace.md, from-d-to-c)")


#: File systems that lie on another computer. SQLite's journal needs memory that all who open the file share, and says "wal" there
#: all the same. 9p is how a virtual Linux sees the drives of its Windows.
_NETWORK = frozenset(("9p", "afs", "ceph", "cifs", "davfs", "fuse.davfs2", "fuse.glusterfs", "fuse.gvfsd-fuse", "fuse.rclone",
                      "fuse.s3fs", "fuse.sshfs", "glusterfs", "lustre", "ncpfs", "nfs", "nfs4", "smb3", "smbfs"))


def _file_system(path: str, mounts: str) -> str:
    """Of the longest mount point over the path, from the text of ``/proc/self/mountinfo``."""
    found, longest = "", -1
    for line in mounts.splitlines():
        before, _, behind = line.partition(" - ")
        point = re.sub(r"\\([0-7]{3})", lambda sign: chr(int(sign[1], 8)), before.split()[4])
        if len(point) >= longest and (path == point or path.startswith(point.rstrip("/") + "/")):
            found, longest = behind.split()[0], len(point)
    return found


def _on_the_network(folder: Path) -> bool:
    real = os.path.realpath(folder)                     # also behind a junction, a link or a letter given to a folder
    if sys.platform != "win32":
        return _file_system(real, Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="replace")) in _NETWORK
    kernel, root = ctypes.WinDLL("kernel32"), ctypes.create_unicode_buffer(len(real) + 2)
    if not kernel.GetVolumePathNameW(ctypes.c_wchar_p(real), root, len(root)):
        root.value = os.path.splitdrive(real)[0] + "\\"
    return kernel.GetDriveTypeW(root) == 4                                            # DRIVE_REMOTE


def check_place(folder: Path, known: bool) -> None:
    """Refuses a network drive and one that is not there. Only a library that was never there before gets its folder made."""
    if _on_the_network(folder):
        raise Refused("network", folder)
    if not os.path.isdir(folder.anchor) or known and not folder.is_dir():
        raise Refused("away", folder)
    _patiently(lambda: folder.mkdir(parents=True, exist_ok=True))


# -- A form -------------------------------------------------------------------------------------------------------------

class Step(NamedTuple):
    """From one form to the next. ``make`` is SQL or a function that gets the connection, inside one transaction. Foreign keys
    are not watched meanwhile (a table can be built anew) and all asked about afterwards. The two numbers only where programs of
    an older form would spoil (``writes_from``) or misread (``reads_from``) the file from now on: a new table or column does not."""
    make: str | Callable[[sqlite3.Connection], None]
    writes_from: int = 0
    reads_from: int = 0


class Form(NamedTuple):
    """A file of the library: its steps, the first one makes form 1. A step that was ever shipped is never changed."""
    file: str
    mark: int                           # ``application_id``, so that another program's file is not taken for ours
    steps: tuple[Step, ...]
    own: tuple[str, ...] = ()           # tables of the listener's work: each has as many rows after a step as before it
    by_number: tuple[str, ...] = ()     # of derived.db: what hangs on the library's numbers, emptied when those mean others
    again: tuple[str, ...] = ()         # of library.db: tables that ``make_again`` can drop and make out of the others, in one go, so
    make_again: Callable[[sqlite3.Connection], None] | None = None          # that a damaged search index is no damaged library


class Opened(NamedTuple):
    """What is known of a file once it may be used."""
    form: int
    edition: str
    names_by: int
    writes: bool                        # False: a newer program's file, which we may only read
    whole: bool                         # False: the last end was none, so somebody should look it over in a quiet moment
    made: int                           # bytes of the file, if it had to be made or brought to its form


_TABLES = """
CREATE TABLE library (
  one INTEGER PRIMARY KEY CHECK (one = 1),
  edition TEXT NOT NULL,              -- at random, and another one each time a copy is given back: numbers may mean others then
  writes_from INTEGER NOT NULL,       -- the oldest form whose programs may still write here
  reads_from INTEGER NOT NULL,        -- and read
  names_by INTEGER NOT NULL,          -- names.RULE when the keys, sort texts and search words were made
  rewritten INTEGER NOT NULL          -- when the empty pages were last given back, in seconds since 1970
) STRICT;
CREATE TABLE step (form INTEGER PRIMARY KEY, at INTEGER NOT NULL, app TEXT NOT NULL) STRICT;
"""


def connect(path: Path, how: str = "rw", factory: type[sqlite3.Connection] = sqlite3.Connection) -> Any:
    """The one place that opens a connection. ``rw``: the one that writes, ``ro``: one that cannot, ``rwc``: a file being made,
    ``copy``: a file that nobody writes now, so that nothing appears beside it. Never makes a file by mistake, and waits for one
    that is held for a moment."""
    return _patiently(lambda: _connect(path.absolute(), how, factory))


def _connect(path: Path, how: str, factory: type[sqlite3.Connection]) -> Any:
    # Where SQLite may not write a file it opens it for reading, says nothing, and stays so. So we ask first; on Windows we keep
    # it open until SQLite has it, and nobody comes between. Linux has no such holding, and there closing it later would take
    # SQLite's own locks away.
    ours = open(path, "r+b") if how == "rw" else None
    if ours and os.name != "nt":
        ours.close()
    connection = None
    try:
        connection = sqlite3.connect(f"{path.as_uri()}?mode={'ro&immutable=1' if how == 'copy' else how}", uri=True, autocommit=True,
                                     timeout=0.25, factory=factory)
        # temp_store: what SQLite sorts stays in memory and wears no system drive. The journal is cut by us alone.
        for line in ("foreign_keys=ON", "temp_store=MEMORY", "trusted_schema=OFF", "cache_size=-8000", "wal_autocheckpoint=0",
                     *(("synchronous=NORMAL",) if how == "rw" else ())):
            connection.execute(f"PRAGMA {line}")
        if how == "rw" and (journal := one(connection, "PRAGMA journal_mode=WAL")) != "wal":
            raise sqlite3.OperationalError(f"no journal but {journal}")
    except BaseException:
        if connection is not None:
            connection.close()
        raise
    finally:
        if ours:
            ours.close()
    return connection


def one(connection: sqlite3.Connection, question: str) -> Any:
    with closing(connection.execute(question)) as cursor:       # one that is left open forbids a copy
        return cursor.fetchone()[0]


def size(path: str | Path) -> int:
    try:
        return os.path.getsize(path)
    except OSError:                                     # not there, or its drive is not: whoever opens it hears the reason
        return 0


def _head(path: Path, form: Form, place: Path) -> int:
    """The file's form from its first hundred bytes, so that a file which is not for us is not even opened."""
    def read() -> bytes:
        with open(path, "rb") as file:
            return file.read(100)

    head = _patiently(read)
    number = {at: int.from_bytes(head[at:at + 4]) for at in (28, 60, 68)}            # pages, user_version, application_id
    page = int.from_bytes(head[16:18]) or 1
    cut_off = not size(f"{path}-wal") and size(path) < number[28] * (65536 if page == 1 else page)
    if len(head) < 100 or head[:16] != b"SQLite format 3\0" or number[68] != form.mark or cut_off:
        logger.warning("[LIBRARY] %s is %s", path.name, "cut off" if cut_off else "no file of ours")
        raise Refused("broken", place)
    return number[60]


def bring(folder: Path, form: Form, *, known: bool = False, app: str = "", edition: str = "") -> Opened:
    """Makes the file ready: it is there, ours, whole as far as its head tells, and of our form. What is not looked at: its
    pages, which takes seconds and is done afterwards in quiet moments, and only after an end that was none."""
    path, made = folder / form.file, False
    _sweep(path)
    if not _patiently(path.exists):
        if form.own and (known or copies(folder) or size(f"{path}-wal")):
            raise Refused("missing", folder)
        _renew(path, form, None, app=app, edition=edition)
        made = True
    number, whole = _head(path, form, folder), not size(f"{path}-wal")
    with closing(connect(path, "copy" if whole else "ro")) as connection:
        edition, writes_from, reads_from, names_by = connection.execute(
            "SELECT edition, writes_from, reads_from, names_by FROM library").fetchone()
    ours = len(form.steps)
    if reads_from > ours:
        raise Refused("newer", folder)
    if number < ours:
        logger.info("[LIBRARY] %s goes from form %d to %d", form.file, number, ours)
        _renew(path, form, path, app=app, keep="before" if form.own else "")
        made = whole = True                             # it was looked through on the way
    return Opened(max(number, ours), edition, names_by, writes_from <= ours, whole, size(path) if made else 0)


def bring_derived(folder: Path, form: Form, edition: str, app: str = "") -> str:
    """The same for what can be made again, and the name of its file: it is never a reason to refuse the library. A broken one is
    put aside and begun anew; a newer program's stays its own, and ours lies beside it. '': it cannot be had just now."""
    try:
        bring(folder, form, app=app, edition=edition)
    except Refused as refused:
        if refused.fault.kind == "newer" and "older" not in form.file:
            form = form._replace(file="derived.older.db")
            return bring_derived(folder, form, edition, app)
        return anew_if_broken(refused, folder, form, edition, app)
    except (sqlite3.Error, OSError) as error:
        return anew_if_broken(error, folder, form, edition, app)
    return form.file


def anew_if_broken(error: Exception, folder: Path, form: Form, edition: str, app: str) -> str:
    try:
        if kind_of(error) in ("broken", "form"):
            derived_anew(folder, form, edition, app)
            return form.file
    except (Refused, sqlite3.Error, OSError) as again:
        error = again
    logger.warning("[LIBRARY] %s cannot be had: %s. The library does without it", form.file, kind_of(error))
    return ""


def empty(form: Form) -> bytes:
    """The form's tables with nothing in them, for a reader whose file is not there."""
    with closing(sqlite3.connect(":memory:", autocommit=True)) as made:
        made.executescript(_TABLES)
        for step in form.steps:
            made.executescript(step.make) if isinstance(step.make, str) else step.make(made)
        return made.serialize()


def derived_anew(folder: Path, form: Form, edition: str, app: str = "") -> None:
    _renew(folder / form.file, form, None, app=app, edition=edition, keep="aside")
    *older, _ = sorted((folder / COPIES).glob("derived.*.aside.*.db")) or [None]
    _gone(file for old in older for file in (old, *_sides(old)))


def bad_tables(path: Path, how: str = "ro") -> list[str]:
    """The tables whose pages or entries cannot be right, "" for the file as a whole. Reads all of it."""
    try:
        with closing(connect(path, how)) as connection:
            if one(connection, "PRAGMA quick_check(1)") == "ok":
                return []
            tables = [name for name, in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")]
            return [name for name in tables if not _whole(connection, name)] or [""]
    except sqlite3.Error as error:
        return [""] if kind_of(error) == "broken" else []           # what cannot be read at all is no finding


def _whole(connection: sqlite3.Connection, table: str) -> bool:
    try:
        return one(connection, 'PRAGMA quick_check("{}")'.format(table.replace('"', '""'))) == "ok"
    except sqlite3.DatabaseError:
        return False


def made_again(connection: sqlite3.Connection, form: Form, bad: list[str]) -> bool:
    """Whether all that is bad could be made out of what is good. A search table ``words`` brings ``words_data`` and others."""
    if form.make_again is None or not all(name in form.again or name.startswith(tuple(f"{table}_" for table in form.again)) for name in bad):
        return False
    try:
        connection.execute("BEGIN IMMEDIATE")
        form.make_again(connection)
        connection.execute("COMMIT")
        return one(connection, "PRAGMA quick_check(1)") == "ok"
    except sqlite3.Error as error:
        if kind_of(error) in PASSING:
            raise
        return False
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


def damage(path: Path) -> Path:
    """A mark beside the library once a page of it was found damaged, so that the next start does not take it for whole. It goes
    with the file."""
    return path.with_name(path.name + ".damaged")


def same_edition(connection: sqlite3.Connection, form: Form, edition: str) -> None:
    """What derived.db says of the library's numbers is about another library after a copy was given back."""
    if one(connection, "SELECT edition FROM library") != edition:
        connection.execute("BEGIN IMMEDIATE")
        for table in form.by_number:
            connection.execute(f'DELETE FROM "{table}"')
        connection.execute("UPDATE library SET edition = ?", (edition,))
        connection.execute("COMMIT")


# -- One file takes another's place ------------------------------------------------------------------------------------

def _sides(path: Path) -> list[Path]:
    return [path.with_name(path.name + end) for end in ("-wal", "-shm", "-journal")]


def _gone(files: Iterable[Path]) -> None:
    for file in files:
        _patiently(lambda file=file: file.unlink(missing_ok=True))


def _sweep(path: Path) -> None:
    """What a kill in the middle of ``_renew`` or ``copy`` left behind: a file half made, and a copy that is only a second name
    of the file in use and would change with it."""
    for left in (path.with_name(path.name + ".next"), path.parent / COPIES / "part.db"):
        _gone((left, *_sides(left)))
    if path.exists() and path.stat().st_nlink > 1:
        for file in (path.parent / COPIES).glob("*.db"):
            if file.samefile(path):
                _take_back(file, path)


def _take_back(kept: Path, path: Path) -> None:
    """An exchange that did not come to its end: what was kept is still the file in use under a second name. Its journal may lie
    with that name alone by now and goes back first."""
    ours, theirs = _sides(path)[0], _sides(kept)[0]
    if size(theirs) and not size(ours):
        shutil.copyfile(theirs, ours)
        _flush(ours)
    _gone((kept, *_sides(kept)))


def _room(folder: Path, need: int) -> None:
    if shutil.disk_usage(folder).free < need:
        raise Refused("room", folder, need // 1_000_000 + 1)


def _flush(path: Path) -> None:
    def flush() -> None:
        with open(path, "r+b") as file:
            os.fsync(file.fileno())

    _patiently(flush)


def _settle(path: Path) -> None:
    """Everything that is still in the journal goes into the file, and the journal goes. Only then is the file alone the library."""
    with closing(connect(path)) as connection:
        if connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise Refused("held", path.parent)


def _counts(connection: sqlite3.Connection, tables: Iterable[str]) -> dict[str, int]:
    there = {name for name, in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
    return {table: one(connection, f'SELECT count(*) FROM "{table}"') for table in tables if table in there}


def _check(connection: sqlite3.Connection, before: dict[str, int]) -> None:
    """Whether a file that was just made is whole and still has every row of the listener's."""
    if (said := one(connection, "PRAGMA quick_check(1)")) != "ok":
        raise Refused("broken") from ValueError(said)
    lost = [table for table, rows in before.items() if _counts(connection, (table,)).get(table) != rows]
    if lost or connection.execute("PRAGMA foreign_key_check").fetchone():
        logger.warning("[LIBRARY] refused: %s", f"rows of {', '.join(lost)} are not what they were" if lost else "a row points at none")
        raise Refused("form")


def _take_steps(made: sqlite3.Connection, form: Form, app: str) -> None:
    for number in range(one(made, "PRAGMA user_version") + 1, len(form.steps) + 1):
        step = form.steps[number - 1]
        made.execute("BEGIN")
        made.executescript(step.make) if isinstance(step.make, str) else step.make(made)
        made.execute(f"PRAGMA user_version={number}")
        made.execute("UPDATE library SET writes_from = max(writes_from, ?), reads_from = max(reads_from, ?)",
                     (step.writes_from, step.reads_from))
        made.execute("INSERT INTO step (form, at, app) VALUES (?, ?, ?)", (number, int(time.time() * 1000), app))
        made.execute("COMMIT")


def _renew(path: Path, form: Form, source: Path | None, *, app: str = "", edition: str = "", keep: str = "", rewritten: bool = False,
           give_way: Callable[[], bool] | None = None, wrote: Callable[[int], None] = lambda bytes_: None) -> None:
    """Makes the file that takes the place of ``path``, out of ``source`` or of nothing, and exchanges the two.

    ``keep``: as what the one before stays in ``copies``; "aside" says that it is broken and is not asked for anything.
    ``give_way``: asked again and again, and a True ends it with nothing changed. ``wrote`` hears the bytes, also then."""
    folder, new = path.parent, path.with_name(path.name + ".next")
    try:
        if path.exists() and keep != "aside":
            _settle(path)
        before: dict[str, int] = {}
        if source is not None:
            _room(folder, 2 * size(source))
            with closing(connect(source, "copy")) as old:
                old.set_progress_handler(give_way, 20_000)
                before = _counts(old, form.own)
                old.execute("VACUUM INTO ?", (new.as_uri(),))           # a name that is no text goes through as well
        with closing(connect(new, "rwc")) as made:
            # Nobody else has this file, and a kill throws it away: until its one flush it needs no journal on the disk.
            for line in ("journal_mode=MEMORY", "synchronous=OFF", "foreign_keys=OFF"):
                made.execute(f"PRAGMA {line}")
            if source is None:
                made.executescript(f"PRAGMA application_id={form.mark}; {_TABLES}")
                made.execute("INSERT INTO library (one, edition, writes_from, reads_from, names_by, rewritten) VALUES (1, ?, 1, 1, ?, 0)",
                             (edition or secrets.token_hex(4), names.RULE))
            elif edition:
                made.execute("UPDATE library SET edition = ?", (edition,))
            if rewritten:
                made.execute("UPDATE library SET rewritten = ?", (int(time.time()),))
            try:
                _take_steps(made, form, app)
            except Exception as error:
                if kind_of(error) in ("full", "disk", "held"):
                    raise
                logger.warning("[LIBRARY] a step of %s failed: %s %s", form.file, type(error).__name__, getattr(error, "sqlite_errorname", ""))
                raise Refused("form") from error
            _check(made, before)
            if missing := set((*form.own, *form.by_number, *form.again)) - set(_counts(made, (*form.own, *form.by_number, *form.again))):
                logger.error("[LIBRARY] %s names tables that no step makes: %s", form.file, ", ".join(sorted(missing)))
                raise Refused("form")
            made.execute("PRAGMA journal_mode=WAL")
        _flush(new)
        wrote(size(new))
        _exchange(new, path, keep)
    except BaseException:
        wrote(size(new))
        _gone((new, *_sides(new)))
        raise


def _exchange(new: Path, path: Path, keep: str) -> None:
    kept = _keep(path, keep) if keep and path.exists() else None
    try:
        # A journal that outlives its file would be played into the next one. What is still in it here belongs to a file that is
        # broken or gone, and is kept with it.
        if size(f"{path}-wal"):
            journal = _sides(kept or _new_name(path.name, path.parent, "aside"))[0]
            shutil.copyfile(f"{path}-wal", journal)
            _flush(journal)
        _gone(_sides(path))
        _patiently(lambda: replace_durable(new, path))
    except BaseException:
        if kept:
            _take_back(kept, path)
        raise
    _gone((damage(path),))


# -- Copies ------------------------------------------------------------------------------------------------------------

class Copy(NamedTuple):
    path: Path
    number: int                         # rising, whatever a clock says
    why: str                            # "week", "before" something big, "aside": a broken file, which is never offered or removed
    day: str                            # "28 December 2026"
    size: int


_COPY = re.compile(r"library\.(\d+)\.(week|before|aside)\.(\d{8})\.db")


def copies(folder: Path) -> list[Copy]:
    """The newest first. Those put aside are not among them."""
    found = ((file, _COPY.fullmatch(file.name)) for file in (folder / COPIES).glob("library.*.db"))
    return sorted((Copy(file, int(name[1]), name[2], f"{(day := datetime.strptime(name[3], '%Y%m%d')).day} {day:%B %Y}", size(file))
                   for file, name in found if name and name[2] != "aside"), key=lambda copy: -copy.number)


def _new_name(file: str, folder: Path, why: str) -> Path:
    (folder / COPIES).mkdir(exist_ok=True)
    numbers = (int(part) for name in os.listdir(folder / COPIES) for part in name.split(".")[1:2] if part.isdigit())
    return folder / COPIES / f"{file.removesuffix('.db')}.{max(numbers, default=0) + 1:04}.{why}.{datetime.now():%Y%m%d}.db"


def _keep(path: Path, why: str) -> Path:
    """A second name for the file, which outlives the exchange. A drive that knows no second names (FAT) gets a real copy."""
    kept = _new_name(path.name, path.parent, why)
    try:
        os.link(path, kept)
    except OSError:
        _room(path.parent, size(path))
        part = kept.with_name("part.db")
        shutil.copyfile(path, part)
        _flush(part)
        replace_durable(part, kept)
    return kept


def _only_the_newest(folder: Path) -> None:
    for why in ("week", "before"):
        for old in [copy for copy in copies(folder) if copy.why == why][KEPT:]:
            _gone((old.path, *_sides(old.path)))


def copy(connection: sqlite3.Connection, folder: Path, why: str, wrote: Callable[[int], None] = lambda bytes_: None) -> Path:
    """A copy of the library as it is now, beside one that writes. It gets its name when it is whole and on the disk, and only
    then does the oldest one go. ``wrote`` hears its bytes, also when it is given up."""
    (folder / COPIES).mkdir(exist_ok=True)
    part = folder / COPIES / "part.db"
    _gone((part, *_sides(part)))
    _room(folder, int(1.1 * one(connection, "PRAGMA page_count") * one(connection, "PRAGMA page_size")))
    try:
        connection.execute("VACUUM INTO ?", (part.as_uri(),))
        if bad_tables(part, "copy"):                            # the copy went wrong, which says nothing of the library
            logger.warning("[LIBRARY] a copy that was just made is damaged, and goes")
            raise Refused("failed")
        _flush(part)
        named = _new_name("library.db", folder, why)
        _patiently(lambda: replace_durable(part, named))
    except BaseException:
        wrote(size(part))
        _gone((part, *_sides(part)))
        raise
    wrote(size(named))
    _only_the_newest(folder)
    return named


def _work(connection: sqlite3.Connection, form: Form) -> bytes:
    """One short number over everything of the listener's. Equal numbers: nothing has changed since."""
    sum_ = hashlib.blake2b(digest_size=16)
    for table in form.own:
        columns = [name for _, name, *_ in connection.execute(f'PRAGMA table_info("{table}")')]
        sum_.update(repr((table, columns)).encode())
        if columns:
            for row in connection.execute("SELECT {} FROM \"{}\"".format(", ".join(f'"{name}"' for name in columns), table)):
                sum_.update(repr(row).encode("utf-8", "surrogatepass"))
    return sum_.digest()


def copy_is_due(connection: sqlite3.Connection, folder: Path, form: Form) -> bool:
    """A week after the last one, if anything of the listener's is another than in it. A last one from the future says that the
    clock was put back: then it is due too, and the next one is counted from the new clock."""
    last = next((copy for copy in copies(folder) if copy.why == "week"), None)
    if last is None:
        return any(_counts(connection, form.own).values())
    age = time.time() - datetime.strptime(last.path.name.split(".")[3], "%Y%m%d").timestamp()
    if -86400 < age < WEEK_S:
        return False
    now = _work(connection, form)
    try:
        with closing(connect(last.path, "copy")) as old:
            return now != _work(old, form)
    except (sqlite3.Error, OSError) as error:           # a copy that cannot be read is none, and no fault of the library's
        logger.warning("[LIBRARY] the last copy cannot be read: %s", kind_of(error))
        return True


def offers(folder: Path, form: Form) -> tuple[list[tuple[Copy, dict[str, int]]], dict[str, int] | None]:
    """The copies with how many rows of the listener's each holds, and the same of the library itself, None if it cannot be read:
    the difference is what a copy lacks."""
    def rows(path: Path, how: str) -> dict[str, int] | None:
        try:
            with closing(connect(path, how)) as connection:
                return _counts(connection, form.own)
        except sqlite3.Error:
            return None

    found = [(copy, rows(copy.path, "copy")) for copy in copies(folder)]
    return [(copy, held) for copy, held in found if held is not None], rows(folder / form.file, "ro")


def give_back(folder: Path, form: Form, source: Path | None, app: str, wrote: Callable[[int], None]) -> None:
    """A copy, or an empty library for None, takes the library's place under a new edition. The one before stays: among the copies
    if it is whole, aside if not. The copy itself stays as well."""
    path, keep = folder / form.file, "before"
    if source is not None:
        try:
            newer = _head(source, form, folder) > len(form.steps)
            with closing(connect(source, "copy")) as connection:
                if newer and one(connection, "SELECT reads_from FROM library") > len(form.steps):
                    raise Refused("newer", folder)
        except (Refused, sqlite3.Error, OSError) as error:
            if kind_of(error) == "broken" or not source.exists():
                raise Refused("copy") from error
            raise
        if bad_tables(source, "copy"):
            raise Refused("copy")
    try:
        if path.exists():
            _head(path, form, folder)
            _settle(path)
    except (Refused, sqlite3.DatabaseError) as error:
        if kind_of(error) != "broken":
            raise
        keep = "aside"
    _renew(path, form, source, app=app, edition=secrets.token_hex(4), keep=keep, wrote=wrote)
    _only_the_newest(folder)


def rewrite_is_due(connection: sqlite3.Connection) -> bool:
    """A quarter of the file is empty, and it was not rewritten this month, on either side of a clock that was changed."""
    pages = one(connection, "PRAGMA page_count")
    return (pages > SMALL_PAGES and 4 * one(connection, "PRAGMA freelist_count") > pages
            and abs(time.time() - one(connection, "SELECT rewritten FROM library")) > MONTH_S)


def rewrite(folder: Path, form: Form, give_way: Callable[[], bool], wrote: Callable[[int], None]) -> None:
    _renew(folder / form.file, form, folder / form.file, rewritten=True, give_way=give_way, wrote=wrote)
