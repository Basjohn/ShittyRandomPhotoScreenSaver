"""Which song comes next: the queue, repeat, shuffle and the way back. Plain Python, and no song is opened here.

- **A queue has a name made up at random, and each entry a number that never comes again in it.** So one song twice is two
  entries, and a place that was kept for another queue is never taken for one in this.
- **The way** is what was played, in its order. Previous goes back on it, and Next forward again until its end; only from
  there on does the order of the queue decide. So the two always undo each other, whatever was chosen by hand between.
- **Shuffled,** the place of each song follows from a number and the song's own identity. A song that is added or gone moves no
  other, a restart goes on in the same order, and nearly nothing has to be kept for it. Every song comes once before any comes
  again. What was added behind the song that plays comes at the end of the round, so nothing that was added stays unheard.
- **Repeating one song** is for its end. Next and Previous of a hand leave it all the same.
"""
from __future__ import annotations

import hashlib
import secrets
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any

OFF, ALL, ONE = REPEATS = ("off", "all", "one")
#: Where a queue came from. Genre, group, mood, playlist, album and artist come with the library.
HAND, FOLDER = "hand", "folder"
#: So much of the way is remembered.
WAY_MOST = 1000
_WHOLE = 2 ** 64


@dataclass(frozen=True)
class Song:
    """What is played: its file, and the library's own number for it. That one stays empty until there is a library."""

    path: str
    library: str | None = None


@dataclass(frozen=True)
class Entry:
    number: int
    song: Song


@dataclass(frozen=True)
class Round:
    """One time through the shuffled queue. ``start``: the place at which it begins, for it may begin with any song.
    ``late``: the entries that came when their place was over already. They close the round, in the order in which they came."""

    seed: int
    number: int = 0
    start: int = 0
    late: tuple[int, ...] = ()


class QueueController:
    def __init__(self) -> None:
        self.repeat, self.shuffled = OFF, False
        self._round = Round(secrets.randbits(63))
        self.open(())

    # what there is ---------------------------------------------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self._entries)

    @property
    def current(self) -> Entry | None:
        return self._entries.get(self._way[self._here]) if self._way else None

    def entry(self, number: int) -> Entry | None:
        return self._entries.get(number)

    def id_of(self, entry: Entry | None) -> str:
        """This entry and no other, in every queue there will ever be. What a window says when it means a song."""
        return f"{self.name}.{entry.number}" if entry else ""

    def by_id(self, name: str) -> Entry | None:
        queue, _, number = name.rpartition(".")
        return self.entry(int(number)) if queue == self.name and number.isascii() and number.isdigit() else None

    def page(self, first: int, most: int) -> Sequence[Entry]:
        """Some entries in the order in which they stand in the queue, whether it is shuffled or not."""
        return list(self._entries.values())[first:first + most]

    # filled -----------------------------------------------------------------------------------------------------------------
    def open(self, songs: Iterable[Song], source: tuple[str, str] = (HAND, "")) -> None:
        """These in place of all others. Repeat and shuffle stay as they are."""
        self.name, self.source = secrets.token_hex(8), source
        self._entries: dict[int, Entry] = {}
        self._last = 0
        self._way: list[int] = []
        self._here = 0
        self._round = Round(secrets.randbits(63))
        self._sorted: dict[int, int] | None = None           # an entry's place in the order, counted from 0
        self._order: list[int] = []
        self._append(songs)
        if self._entries:
            self._begin_at(self._in_order()[0])

    def add(self, songs: Iterable[Song]) -> None:
        """Behind all others. Into an empty queue: as ``open``, but for the name."""
        added = self._append(songs)
        if not self._way:
            if self._entries:
                self._begin_at(self._in_order()[0])
        elif self.shuffled:
            self._in_order()
            reached = self._sorted[self._way[-1]]
            if over := [number for number in added if self._sorted[number] < reached]:
                self._set_round(replace(self._round, late=(*self._round.late, *over)))

    def _append(self, songs: Iterable[Song]) -> list[int]:
        added = []
        for song in songs:
            self._last += 1
            self._entries[self._last] = Entry(self._last, song)
            added.append(self._last)
        self._sorted = None
        return added

    # where it goes ----------------------------------------------------------------------------------------------------------
    def following(self) -> Entry | None:
        """What comes by itself when this song is over. It only looks, so the engine can have it long before."""
        if self.repeat == ONE:
            return self.current
        return self._ahead()[0]

    def go_on(self) -> bool:
        """This song is over. True: what ``following`` said is the current one now. False: that was the last, and the queue
        stands at its beginning again."""
        if self.repeat == ONE and self._way:
            return True
        last = self.following() is None
        self._step(*self._ahead(round_again=True))
        return not last

    def next(self) -> Entry | None:
        """A hand wants the one behind this. None: there is none."""
        entry, turn = self._ahead()
        return self._step(entry, turn)

    def _step(self, entry: Entry | None, turn: Round) -> Entry | None:
        if entry is None:
            return None
        if self._here + 1 < len(self._way):
            self._here += 1
            return entry
        if turn is not self._round:
            self._set_round(turn)
        self._put(entry.number)
        return entry

    def _put(self, number: int) -> None:
        """At the end of the way, which ends here."""
        self._way = [*self._way[:self._here + 1], number][-WAY_MOST:]
        self._here = len(self._way) - 1

    def previous(self) -> Entry | None:
        """A hand wants the one before. None: there is none."""
        if not self._way:
            return None
        if self._here:
            self._here -= 1
            return self.current
        order = self._in_order()
        place = self._sorted[self._way[0]] - 1
        if place < 0 and (self.shuffled or self.repeat != ALL):      # what the round before ended with, nobody knows any more
            return None
        self._way.insert(0, order[place])
        return self.current

    def choose(self, number: int) -> Entry | None:
        """A hand has picked this one. Shuffled, a new round begins with it: all the others come behind it."""
        if number not in self._entries:
            return None
        self._put(number)
        if self.shuffled:
            self._begin_round_with(number)
        return self.current

    def set_shuffled(self, on: bool) -> None:
        """On: another order every time, and this song is its first. Off: on in the order of the queue, from this song."""
        if on == self.shuffled:
            return
        self.shuffled, self._sorted = on, None
        del self._way[self._here + 1:]
        if on:
            self._set_round(Round(secrets.randbits(63)))
            if self._way:
                self._begin_round_with(self._way[self._here])

    # the order --------------------------------------------------------------------------------------------------------------
    def _ahead(self, *, round_again: bool = False) -> tuple[Entry | None, Round]:
        """What is behind the current one, and the round it belongs to."""
        if not self._way:
            return None, self._round
        if self._here + 1 < len(self._way):
            return self._entries[self._way[self._here + 1]], self._round
        order = self._in_order()
        place = self._sorted[self._way[-1]] + 1
        if place < len(order):
            return self._entries[order[place]], self._round
        if self.repeat != ALL and not round_again:
            return None, self._round
        if not self.shuffled:
            return self._entries[order[0]], self._round
        turn = Round(self._round.seed, self._round.number + 1)
        ranks = self._ranks(turn)
        if len(ranks) > 1 and min(ranks, key=ranks.__getitem__) == self._way[-1]:       # not the same one twice in a row
            turn = replace(turn, start=(ranks[self._way[-1]] + 1) % _WHOLE)
            ranks = self._ranks(turn)
        return self._entries[min(ranks, key=ranks.__getitem__)], turn

    def _in_order(self) -> list[int]:
        if self._sorted is None:
            if self.shuffled:
                ranks = self._ranks(self._round)
                self._order = sorted(ranks, key=ranks.__getitem__)
            else:
                self._order = list(self._entries)
            self._sorted = {number: place for place, number in enumerate(self._order)}
        return self._order

    def _ranks(self, turn: Round) -> dict[int, int]:
        """Where each entry stands in this round. A song that is there twice has two places, by which of the two it is."""
        seen: dict[str, int] = {}
        ranks, late = {}, {number: place for place, number in enumerate(turn.late, _WHOLE)}
        begin = hashlib.blake2b(f"{turn.seed}.{turn.number}.".encode("ascii"), digest_size=8)
        for entry in self._entries.values():
            identity = entry.song.library or entry.song.path
            which = seen[identity] = seen.get(identity, 0) + 1
            own = begin.copy()
            own.update(f"{which}.{identity}".encode("utf-8", "surrogatepass"))
            ranks[entry.number] = late.get(entry.number, (int.from_bytes(own.digest(), "big") - turn.start) % _WHOLE)
        return ranks

    def _begin_at(self, number: int) -> None:
        self._way, self._here = [number], 0

    def _begin_round_with(self, number: int) -> None:
        plain = replace(self._round, start=0, late=())
        self._set_round(replace(plain, start=self._ranks(plain)[number]))

    def _set_round(self, turn: Round) -> None:
        self._round, self._sorted = turn, None

    @property
    def mark(self) -> tuple:
        """Another one when anything has changed that ``record`` tells."""
        return self.name, self._last, self.repeat, self.shuffled, self._round

    # kept -------------------------------------------------------------------------------------------------------------------
    def record(self) -> dict[str, Any]:
        """All of it but the current entry, which changes more often and is kept apart."""
        turn = self._round
        return {
            "name": self.name, "source": list(self.source), "last": self._last, "repeat": self.repeat, "shuffled": self.shuffled,
            "round": [turn.seed, turn.number, turn.start, list(turn.late)],
            "entries": [[entry.number, entry.song.path, entry.song.library] for entry in self._entries.values()],
        }

    def restore(self, record: dict[str, Any], current: int | None) -> None:
        """What ``record`` gave, and the entry that was the current one then. Raises for anything else, and changes nothing."""
        entries = {}
        for number, path, library in record["entries"]:
            if not (type(number) is int and 0 < number <= record["last"] and number not in entries and isinstance(path, str)
                    and isinstance(library, str | None)):
                raise ValueError(f"no entry of a queue: {number!r}")
            entries[number] = Entry(number, Song(path, library))
        name, (kind, value), repeat = record["name"], record["source"], record["repeat"]
        seed, number, start, late = record["round"]
        if not (isinstance(name, str) and name and isinstance(kind, str) and isinstance(value, str) and repeat in REPEATS
                and all(type(one) is int for one in (seed, number, start, *late))):
            raise ValueError("no queue")
        self.name, self.source, self.repeat, self.shuffled = name, (kind, value), repeat, bool(record["shuffled"])
        self._entries, self._last = entries, record["last"]
        self._set_round(Round(seed, number, start, tuple(late)))
        self._way, self._here = [], 0
        if entries:
            self._begin_at(current if current in entries else self._in_order()[0])
