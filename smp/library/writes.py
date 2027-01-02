"""What each event may write, what was written, and the brake on work that nobody waits for.

Operator, 2 January 2027: "be careful of waste/churn, especially on I/O ... after we're confident it won't go rogue". So whoever
writes says for which event, out of the table below and nowhere else; the same table stands in
``Docs/Future_Work/ShittyMusicPlayer/Workspace.md#lean-library``, and a test holds the two together. A new idea gets its row
first.

The bytes are counted where SQLite itself keeps count, in the index of its journal (``-shm``, https://www.sqlite.org/walformat.html):
how many pages went into the journal, and which, so that a cut knows how many went on into the file. That is what a disk is given,
and it agrees with what the system says of the process, which the tests compare.
"""
from __future__ import annotations

import array
import os
import sqlite3
import struct
import threading
import time
from collections import Counter
from collections.abc import Callable, Collection, Hashable
from io import FileIO
from typing import NamedTuple

from core.logging.logger import get_logger

logger = get_logger(__name__)

KB, MB = 1000, 1_000_000
#: Everything may write this much without being asked about songs: one song alone touches whole pages of every order.
FREE = 1 * MB
HOUR_S, DAY_S = 3600.0, 86400.0


class Event(NamedTuple):
    """``song``: bytes for each song (or folder, or list) it is about, once a day however often that one comes again: a circle
    raises nothing. ``size``: so many times the file, for what goes over all of it. ``hour``: bytes in an hour. ``hand``: the
    listener's own; it is measured act by act and never held back, only the log speaks. ``flush``: on the disk when answered."""
    song: int = 0
    size: float = 0
    hour: int = 0
    hand: bool = False
    flush: bool = False
    file: str = "library"


EVENTS = {
    "scan": Event(song=32 * KB, hour=2000 * MB),
    "moved": Event(song=32 * KB, hour=200 * MB),
    "away": Event(song=32 * KB, hour=10 * MB),
    "names": Event(song=32 * KB, hour=2000 * MB),
    "heart": Event(song=64 * KB, hand=True),
    "played": Event(song=64 * KB, hand=True),
    "list": Event(song=64 * KB, hand=True, flush=True),
    "edit": Event(song=64 * KB, hand=True, flush=True),
    "picture": Event(song=64 * KB, hand=True, flush=True),
    "clear": Event(song=64 * KB, hand=True, flush=True),
    "measured": Event(song=128 * KB, hour=500 * MB, file="derived"),
    "lookup": Event(song=32 * KB, hour=100 * MB, file="derived"),
    "cover": Event(song=16 * KB, hour=100 * MB, file="derived"),
    "renew": Event(size=1, hand=True),
    "copy": Event(size=2, hour=2000 * MB),
    "rewrite": Event(size=3, hour=2000 * MB),
}


class Journal:
    """Counts what one connection writes: ``written`` after each of its transactions, ``cut`` when the journal goes into the
    file. Good only while that connection is the one that writes and cuts.

    The index stays open as long as the connection: on Linux a process that closes a file loses every lock it has on it, SQLite's
    too. So there it is closed after the connection, and on Windows before it, or SQLite could not remove the file."""

    def __init__(self, path: object) -> None:
        self._index, self._file, self._seen, self._salt = f"{path}-shm", f"{path}-wal", 0, b""
        self._open: FileIO | None = None
        self._owed: Counter[str] = Counter()            # pages in the journal that are not in the file yet, by event
        self.pages = 0                                  # how long it is
        self.page, self._long = 4096, 0

    def begin(self) -> None:
        """The connection is open. What an earlier end left in the journal is not counted again."""
        self._look()
        self._seen, self._long = self.pages, self._length()

    @property
    def bytes(self) -> int:
        return self.pages * (self.page + 24)

    def shut(self, connection: sqlite3.Connection) -> None:
        """Both, in the order that the system wants."""
        for it in (self._open, connection) if os.name == "nt" else (connection, self._open):
            if it is not None:
                it.close()

    def _length(self) -> int:
        try:
            return os.path.getsize(self._file)
        except FileNotFoundError:
            return 0

    def _look(self, whole: bool = False) -> tuple[int, bytes]:
        """How many of its pages are in the file already, and the numbers of its pages where they are asked for. The eight bytes
        at 120 are left out: another program's lock may lie on them."""
        try:
            file = self._open = self._open or FileIO(self._index)
            head, done = file.seek(0) or file.read(48), file.seek(96) and file.read(4)
            rest = file.seek(136) and file.read() if whole else b""
        except OSError:                                 # not there before the first write, or held: then the next look counts it
            return 0, b""
        if len(done) < 4:
            return 0, b""
        self.pages, = struct.unpack_from("=I", head, 16)
        size, = struct.unpack_from("=H", head, 14)
        self.page = 65536 if size == 1 else size or self.page
        if head[32:40] != self._salt:                   # begun anew from its first page
            self._seen, self._salt = 0, head[32:40]
        return struct.unpack("=I", done)[0], rest

    def written(self, event: str) -> int:
        """Bytes that went into the journal since the last look, each page with the line before it. A big transaction that was
        taken back has written too: that shows in the journal's length."""
        self._look()
        new, began = max(0, self.pages - self._seen), not self._seen
        self._seen = self.pages
        if new:
            self._owed[event] += new
        longer, self._long = self._length() - self._long, max(self._long, self._length())
        return max(longer, new and new * (self.page + 24) + 32 * began)

    def cut(self, connection: sqlite3.Connection) -> dict[str, int]:
        """Puts the journal into the file and empties it, and says for which event how many bytes that were. A reader that is still
        at an older moment keeps part of it; that part goes the next time, and nobody is waited for."""
        done, raw = self._look(whole=True)
        connection.execute("PRAGMA busy_timeout=0")
        try:
            busy = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        finally:
            connection.execute("PRAGMA busy_timeout=250")
        all_, (now, _) = self.pages, self._look()
        end, pages = now if busy else all_, array.array("I")
        for start in range(-136, len(raw), 32768):      # each part of the index begins with the numbers of up to 4096 pages
            pages.frombytes(raw[max(start, 0):start + 16384])
        bytes_, owed = len(set(pages[done:end])) * self.page, self._owed.total()
        parts = {event: bytes_ * part // owed for event, part in self._owed.items()} if owed else {}
        if not busy:
            self._owed.clear()
            self._long = 0
        return parts


class Brake:
    """Holds the table above against what was written. It goes by a clock that nobody can put back."""

    def __init__(self, size: Callable[[str], int], clock: Callable[[], float] = time.monotonic) -> None:
        self._size, self._clock, self._guard = size, clock, threading.Lock()
        self._songs: dict[str, set[int]] = {}
        self._since: dict[tuple[str, float], tuple[float, int]] = {}        # (event, span) -> when it began, bytes since
        self.written: Counter[str] = Counter()
        self.stopped: set[str] = set()

    def _in(self, name: str, span: float, bytes_: int) -> tuple[int, bool]:
        """The bytes in this hour or day, and whether it has just begun."""
        now = self._clock()
        began, before = self._since.get((name, span), (now, 0))
        new = now - began >= span or not before
        self._since[name, span] = (now, bytes_) if new else (began, before + bytes_)
        return self._since[name, span][1], new

    def charge(self, name: str, bytes_: int, songs: Collection[Hashable] = ()) -> bool:
        """Whether this was too much, for the first time. Work that nobody waits for is over then until the next start."""
        if not bytes_ and not songs:
            return False
        event = EVENTS[name]
        with self._guard:
            self.written[name] += bytes_
            if event.hand:
                if songs and bytes_ > FREE + event.song * len(songs):
                    logger.warning("[LIBRARY] %s wrote %s for %d songs at once: more than its row in EVENTS says", name, told(bytes_), len(songs))
                return False
            hour, _ = self._in(name, HOUR_S, bytes_)
            day, new = self._in(name, DAY_S, bytes_)
            known = self._songs.setdefault(name, set())
            if new:
                known.clear()
            known.update(map(hash, songs))
            most = FREE + event.song * len(known) + int(event.size * self._size(event.file) if event.size else 0)
            if name in self.stopped or day <= most and hour <= event.hour:
                return False
            self.stopped.add(name)
        logger.warning("[LIBRARY] %s stops until the next start: it wrote %s today for %d songs, where %s are right, and %s this hour, "
                       "where %s are. Since the start: %s", name, told(day), len(known), told(most), told(hour), told(event.hour), self.summary())
        return True

    def summary(self) -> str:
        return ", ".join(f"{name} {told(bytes_)}" for name, bytes_ in self.written.most_common()) or "nothing"


def told(bytes_: int) -> str:
    return f"{bytes_ / MB:.1f} MB" if bytes_ >= MB else f"{bytes_ / KB:.0f} kB"
