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
DAY_S = 86400.0


class Event(NamedTuple):
    """``song``: bytes for each song (or folder, or list) it is about, once a day however often that one comes again: a circle
    raises nothing. ``size``: so many times the file, for what goes over all of it. ``day``: bytes in a day, against a circle that
    gives its songs ever new names. ``hand``: the listener's own; it is never held back, and above its measure the log says so
    once a day. ``flush``: on the disk when answered."""
    song: int = 0
    size: float = 0
    day: int = 0
    hand: bool = False
    flush: bool = False
    file: str = "library"


# Measured with the tables of Library_Store.md, 200,000 songs: a scan puts 22 kB a song into the journal in pieces of 500 and 37 in
# pieces of ten, and up to as much again goes into the file. L4 measures it again with the real scanner.
EVENTS = {
    "scan": Event(song=100 * KB, day=16_000 * MB),
    "moved": Event(song=100 * KB, day=4000 * MB),
    "away": Event(song=100 * KB, day=100 * MB),
    "shown": Event(song=100 * KB, day=16_000 * MB),
    "heart": Event(song=64 * KB, hand=True),
    "played": Event(song=128 * KB, hand=True),
    "list": Event(song=64 * KB, hand=True, flush=True),
    "edit": Event(song=300 * KB, hand=True, flush=True),
    "picture": Event(song=64 * KB, hand=True, flush=True),
    "clear": Event(song=100 * KB, hand=True, flush=True),
    "measured": Event(song=128 * KB, day=8000 * MB, file="derived"),
    "lookup": Event(song=32 * KB, day=500 * MB, file="derived"),
    "cover": Event(song=32 * KB, day=1000 * MB, file="derived"),
    "renew": Event(size=2, hand=True),
    "kept": Event(size=1, hand=True),
    "copy": Event(size=4),
    "rewrite": Event(size=3),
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
        self.page, self.torn = 4096, False

    def begin(self) -> None:
        """The connection is open. What an earlier end left in the journal is not counted again."""
        self._look()
        self._seen = self.pages

    @property
    def bytes(self) -> int:
        return self.pages * (self.page + 24)

    def shut(self, connection: sqlite3.Connection) -> None:
        """Both, in the order that the system wants."""
        for it in (self._open, connection) if os.name == "nt" else (connection, self._open):
            try:
                if it is not None:
                    it.close()
            except (OSError, sqlite3.Error):            # the drive is gone, and with it whatever there was to close
                logger.warning("[LIBRARY] a file could not be closed")

    def _length(self) -> int:
        try:
            return os.path.getsize(self._file)
        except OSError:                                 # not there, or the drive does not answer: it goes by the pages alone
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

    def written(self, event: str, kept: bool = True) -> int:
        """Bytes that went into the journal since the last look, each page with the line before it. ``kept``: False for a
        transaction that was taken back. A small one stayed in memory; a big one has written behind the last that counts, and
        the next one writes over it: then ``torn`` asks for a cut."""
        self._look()
        new, began = max(0, self.pages - self._seen), not self._seen
        self._seen = self.pages
        if new:
            self._owed[event] += new
        bytes_ = new and new * (self.page + 24) + 32 * began
        behind = self._length() - 32 - self.bytes
        self.torn = not kept and behind > 0
        return bytes_ + behind if self.torn else bytes_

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
            self.torn = False
        return parts


class _Day:
    """What one event wrote since it began, and for which songs. Those of the day before count as well: their last pages go into
    the file only now."""

    def __init__(self, began: float, before: set[int]) -> None:
        self.began, self.before, self.songs, self.bytes, self.said = began, before, set[int](), 0, False
        self.known = len(before)

    def add(self, bytes_: int, songs: Collection[Hashable]) -> None:
        self.bytes += bytes_
        for song in map(hash, songs):
            if song not in self.songs:
                self.songs.add(song)
                self.known += song not in self.before


class Brake:
    """Holds the table above against what was written. It goes by a clock that nobody can put back."""

    def __init__(self, size: Callable[[str], int], clock: Callable[[], float] = time.monotonic) -> None:
        self._size, self._clock, self._guard = size, clock, threading.Lock()
        self._days: dict[str, _Day] = {}
        self.written: Counter[str] = Counter()
        self.stopped: set[str] = set()

    def charge(self, name: str, bytes_: int, songs: Collection[Hashable] = ()) -> bool:
        """Whether this was too much, for the first time. Work that nobody waits for is over then until the next start."""
        if not bytes_ and not songs:
            return False
        event, now = EVENTS[name], self._clock()
        with self._guard:
            self.written[name] += bytes_
            day = self._days.get(name)
            if day is None or now - day.began >= DAY_S:
                day = self._days[name] = _Day(now, day.songs if day else set())
            day.add(bytes_, songs)
            most = FREE + event.song * day.known + int(event.size * self._size(event.file) if event.size else 0)
            most = min(most, event.day or most)
            if day.said or name in self.stopped or day.bytes <= most:
                return False
            day.said = True
            if not event.hand:
                self.stopped.add(name)
        logger.warning("[LIBRARY] %s %s: it wrote %s today for %d songs, where %s are right. Since the start: %s", name,
                       "goes on, for the listener does it" if event.hand else "stops until the next start", told(day.bytes), day.known,
                       told(most), self.summary())
        return not event.hand

    def summary(self) -> str:
        return ", ".join(f"{name} {told(bytes_)}" for name, bytes_ in self.written.most_common()) or "nothing"


def told(bytes_: int) -> str:
    return f"{bytes_ / MB:.1f} MB" if bytes_ >= MB else f"{bytes_ / KB:.0f} kB"
