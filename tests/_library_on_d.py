"""What the tests of the player's library stand on: a folder of their own on the hard disk, made-up tables, a store that is asked
and answers at once, what the system says a process wrote, and a program that is killed at a chosen line.

Every file of these tests lies under ``files.place_of_trials()`` in a folder that goes when its test ends. Nothing is ever
opened in a user's real folders; the store itself refuses that in a run from source.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from smp.library import files                           # noqa: E402
from smp.library.files import Form, Step                # noqa: E402
from smp.library.store import Answer, Store             # noqa: E402

MARK, MARK_2 = 0x534D5031, 0x534D5032
FIRST = """
CREATE TABLE song (id INTEGER PRIMARY KEY AUTOINCREMENT, batch INTEGER NOT NULL, title TEXT NOT NULL, by_title TEXT NOT NULL) STRICT;
CREATE INDEX song_title ON song (by_title, id);
CREATE TABLE own (song INTEGER PRIMARY KEY REFERENCES song ON DELETE CASCADE, liked INTEGER) STRICT;
CREATE TABLE list (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL) STRICT;
"""
SECOND = """
CREATE TABLE list_2 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, place INTEGER NOT NULL DEFAULT 0) STRICT;
INSERT INTO list_2 (id, name) SELECT id, name FROM list;
DROP TABLE list;
ALTER TABLE list_2 RENAME TO list;
ALTER TABLE own ADD COLUMN rating INTEGER;
"""
LIBRARY = Form("library.db", MARK, (Step(FIRST),), own=("own", "list"))
NEXT = LIBRARY._replace(steps=(Step(FIRST), Step(SECOND)))
DERIVED = Form("derived.db", MARK_2, (Step("""
CREATE TABLE sound (key BLOB PRIMARY KEY, loudness REAL) STRICT;
CREATE TABLE album_sound (album INTEGER PRIMARY KEY, loudness REAL) STRICT;
"""),), by_number=("album_sound",))
#: So many songs come in one batch of ``add``: a batch is there whole or not at all.
BATCH = 5


def add(batch: int, songs: int = BATCH, title: str = "a song") -> Callable[[sqlite3.Connection], list[int]]:
    """A piece: a batch of songs, and a heart for each of them in another table."""
    def piece(library: sqlite3.Connection) -> list[int]:
        numbers = [library.execute("INSERT INTO song (batch, title, by_title) VALUES (?, ?, ?)",
                                   (batch, f"{title} {n}", f"{hash((batch, n)) & 0xFFFFFFFF:08x}{title}")).lastrowid for n in range(songs)]
        library.executemany("INSERT INTO own (song, liked) VALUES (?, ?)", ((number, batch) for number in numbers))
        return numbers
    return piece


def batches(library: sqlite3.Connection, size: int = BATCH) -> set[int]:
    """The batches that are there, each asserted to be whole."""
    rows = library.execute("SELECT batch, count(*), count(liked) FROM song LEFT JOIN own ON own.song = song.id GROUP BY batch").fetchall()
    assert all(songs == hearts == size for _, songs, hearts in rows), f"half a batch: {rows}"
    return {batch for batch, *_ in rows}


@contextmanager
def run_folder(name: str = "run") -> Iterator[Path]:
    """A folder of its own. Nothing is there before, nothing stays, also of a test that failed with its store open."""
    root = files.place_of_trials() / f"{name}-{uuid.uuid4().hex[:8]}"
    root.mkdir(parents=True)
    try:
        yield root
    finally:
        for store in _asked:
            store.store.close()
            store.store.wait_closed(20)
        _asked.clear()
        for attempt in range(20):                       # a killed process lets go of its files a moment later
            shutil.rmtree(root, ignore_errors=attempt < 19)
            if not root.exists():
                break
            time.sleep(0.05)


_asked: list[Asked] = []


class Asked:
    """A store whose answers are waited for, as only a test may."""

    def __init__(self, folder: Path, library: Form = LIBRARY, derived: Form = DERIVED, **more: Any) -> None:
        self.heard: list[str] = []
        self.store = Store(folder, library, derived, deliver=lambda call: call(), told=lambda fault: self.heard.append(fault.kind if fault else ""),
                           app="tests", **more)
        _asked.append(self)

    def __call__(self, ask: str, *args: Any, **more: Any) -> Answer:
        over, answers = threading.Event(), []
        getattr(self.store, ask)(*args, then=lambda answer: (answers.append(answer), over.set()), **more)
        assert over.wait(60), f"no answer to {ask}"
        return answers[0]

    def bring(self, event: str, piece: Callable[[sqlite3.Connection], Any], songs: Any = ()) -> Answer:
        """As the scanner does, for the library that is open."""
        return self.store.write_and_wait(event, piece, songs=songs, edition=self.store._heard)

    def get(self, sql: str) -> list[tuple]:
        answer = self("ask", lambda library: library.execute(sql).fetchall())
        assert answer.fault is None, answer.fault
        return answer.value

    def close(self) -> None:
        self.store.close()
        assert self.store.wait_closed(60), "the store does not end"


@contextmanager
def opened(folder: Path, library: Form = LIBRARY, derived: Form = DERIVED, **more: Any) -> Iterator[Asked]:
    store = Asked(folder, library, derived, **more)
    try:
        answer = store("open")
        assert answer.fault is None, answer.fault
        store.opened = answer.value
        yield store
    finally:
        store.close()


def look(path: Path, question: str) -> list[tuple]:
    """Asked of a file that nobody has open, without leaving a trace beside it."""
    with closing(files.connect(path, "copy")) as connection:
        return connection.execute(question).fetchall()


class _Counters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("reads", "writes", "others", "read", "written", "other")]


def system_says() -> int:
    """The bytes this process gave to the system to write, whatever file they went to."""
    if os.name == "nt":
        kernel, counters = ctypes.WinDLL("kernel32"), _Counters()
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        assert kernel.GetProcessIoCounters(ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(counters))
        return counters.written
    return int(Path("/proc/self/io").read_text().split("wchar:")[1].split()[0])


class _All(ctypes.Structure):
    _fields_ = [("times", ctypes.c_uint64 * 4), ("counts", ctypes.c_uint32 * 4), ("io", _Counters)]


_job: list[Any] = []


def children_wrote() -> tuple[int, int]:
    """How many programs ``start`` has started, and what they wrote, also those that were killed. Linux does not tell."""
    if not _job:
        return 0, 0
    said = _All()
    assert ctypes.WinDLL("kernel32").QueryInformationJobObject(_job[0], 8, ctypes.byref(said), ctypes.sizeof(said), None)
    return said.counts[1], said.io.written


# -- The program that is killed ------------------------------------------------------------------------------------------

def start(what: str, folder: Path, line: int = 0) -> subprocess.Popen:
    process = subprocess.Popen([sys.executable, str(Path(__file__)), what, str(folder), str(line)], cwd=ROOT, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if os.name == "nt":                                 # one job for all of them, which adds up what they write
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateJobObjectW.restype = ctypes.c_void_p
        if not _job:
            _job.append(ctypes.c_void_p(kernel.CreateJobObjectW(None, None)))
        assert kernel.AssignProcessToJobObject(_job[0], ctypes.c_void_p(int(process._handle)))
    return process


def _say(*words: object) -> None:
    print(*words, flush=True)


def _stop_at(line: int, careless: str) -> dict[tuple[str, int], int]:
    """Counts the lines of ``files.py``, or of this file's careless way alone, as the store's threads run them, and stands still
    before the chosen one until somebody kills us. Gives for each line when it was first run."""
    ran, first = [0], {}

    def trace(frame: Any, event: str, _: Any) -> Any:
        if event == "call":
            return trace if (frame.f_code.co_name.startswith("careless") if careless else frame.f_code.co_filename == files.__file__) else None
        if event == "line":
            ran[0] += 1
            first.setdefault((frame.f_code.co_name, frame.f_lineno), ran[0])
            if ran[0] == line:
                _say("here", frame.f_code.co_name, frame.f_lineno)
                time.sleep(600)
        return trace

    threading.settrace(trace)
    return first


def careless_form(path: Path, form: Form, source: Path | None, **_: Any) -> None:
    """The control: the steps are taken in the file itself, line by line."""
    with closing(sqlite3.connect(path, autocommit=True)) as library:
        for line in SECOND.strip().split(";\n"):
            library.execute(line.rstrip(";"))
        library.execute("PRAGMA user_version=2")


def careless_copy(connection: sqlite3.Connection, folder: Path, why: str, *_: Any) -> Path:
    """The control: the copy has its name before it is whole."""
    made = files._new_name("library.db", folder, why)
    with open(made, "wb") as target:
        data = (folder / "library.db").read_bytes()
        for at in range(0, len(data), 8192):
            target.write(data[at:at + 8192])
            target.flush()
    return made


def careless_piece(batch: int) -> Callable[[sqlite3.Connection], None]:
    """The control: what belongs together is committed in two."""
    def piece(library: sqlite3.Connection) -> None:
        numbers = [library.execute("INSERT INTO song (batch, title, by_title) VALUES (?, '', '')", (batch,)).lastrowid for _ in range(BATCH)]
        library.execute("COMMIT")
        time.sleep(0.002)
        library.execute("BEGIN IMMEDIATE")
        library.executemany("INSERT INTO own (song) VALUES (?)", ((number,) for number in numbers))
    return piece


def main(what: str, folder: Path, line: int) -> None:
    what, _, careless = what.partition("-")
    if careless:
        files._renew = careless_form if what == "form" else files._renew
        files.copy = careless_copy if what == "copy" else files.copy
    ran = _stop_at(line, careless) if line else {}
    store = Asked(folder, NEXT if what == "form" else LIBRARY)
    answer = store("open")
    assert answer.fault is None, answer.fault
    if what != "form":
        ran.clear()                                     # the opening is the form's case
    if what == "write":                                 # until it is killed
        for batch in range(1_000_000):
            store("write", ("heart", "list")[batch % 8 == 7], (careless_piece if careless else add)(batch), songs=(batch,))
            _say(batch)
    elif what == "leave":                               # Python ends with a full row and nobody has closed the store
        for batch in range(60):
            store.store.write("heart", lambda library, batch=batch: (time.sleep(0.003), add(batch)(library)), songs=(batch,))
        if careless:
            os._exit(0)
        return
    elif what == "count":                               # our count, beside what the system says
        before = system_says()
        scanned = [store.bring("scan", add(n, 200), range(200)) for n in range(20)]
        hearts = [store("write", "heart", add(-1 - n), songs=(n,)) for n in range(10)]
        copied = store("copy_now")
        assert not any(answer.fault for answer in (*scanned, *hearts, copied))
        store.store._reader.end(), store.store._writer.end()
        store.close()
        _say(system_says() - before, *(f"{name}={bytes_}" for name, bytes_ in store.store._brake.written.items() if name != "renew"))
        return
    elif what == "hold":                                # has the library, until it is killed
        _say("has it")
        time.sleep(600)
    elif what == "copy":
        assert store("copy_now").fault is None
    elif what == "back":
        assert store("give_back", files.copies(folder)[0]).fault is None
    _say("ran", *sorted(ran.values()))
    store.close()


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]))
