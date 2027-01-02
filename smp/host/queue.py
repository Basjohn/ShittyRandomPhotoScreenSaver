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
    #: Which one of this song it is, counted from 1. It never changes, so none that is moved or taken out moves another one's
    #: place in the shuffled order.
    twin: int = 1


@dataclass(frozen=True)
class Round:
    """One time through the shuffled queue. ``start``: the place at which it begins, for it may begin with any song.
    ``late``: the entries that came when their place was over already. They close the round, in the order in which they came."""

    seed: int
    number: int = 0
    start: int = 0
    late: tuple[int, ...] = ()


def _identity(song: Song) -> str:
    """What makes it the same song: where the library has a number for it, a file that was moved stays what it was."""
    return song.library or song.path


class QueueController:
    def __init__(self) -> None:
        self.repeat, self.shuffled = OFF, False
        self._round = Round(secrets.randbits(63))
        self._coming: tuple[Round, int, Round, list[int]] | None = None      # the round after this one, once it was asked for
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
        self._last = self._edits = 0
        self._twins: dict[str, int] = {}                     # by song: how many of it there have been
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
            twin = self._twins[_identity(song)] = self._twins.get(_identity(song), 0) + 1
            self._entries[self._last] = Entry(self._last, song, twin)
            added.append(self._last)
        self._sorted = None
        return added

    # changed ----------------------------------------------------------------------------------------------------------------
    def remove(self, numbers: Iterable[int]) -> bool:
        """These go. If the current one is among them, the one behind it is the current one now. False: there was none, and the
        queue stands at its beginning, or is empty."""
        gone = self._entries.keys() & set(numbers)
        if not gone:
            return True
        here, behind = self._way[self._here], None
        if here in gone:                                      # found before the order is another one
            order = self._in_order()
            behind = next((number for number in order[self._sorted[self._way[-1]] + 1:] if number not in gone), None)
        before = sum(number not in gone for number in self._way[:self._here])
        self._way = [number for number in self._way if number not in gone]
        for number in gone:
            del self._entries[number]
        self._set_round(replace(self._round, late=tuple(number for number in self._round.late if number not in gone)))
        self._edits += 1
        self._here = before
        if here not in gone or before < len(self._way):       # it is still there, or the way leads on
            return True
        if not self._entries:
            return False
        goes_on = behind is not None or self.repeat == ALL
        if behind is None:
            if self.shuffled:
                self._set_round(Round(self._round.seed, self._round.number + 1))
            behind = self._in_order()[0]
        self._way.append(behind)
        return goes_on

    def move(self, numbers: Iterable[int], before: int | None) -> None:
        """These stand together before that one now, in the order in which they are named; ``None``: behind all others. In a
        queue that is not shuffled the next one is what now stands behind the current one. A shuffled order stays as it is."""
        moved = [number for number in dict.fromkeys(numbers) if number in self._entries]
        taken, order = set(moved), list(self._entries)
        until = order.index(before) if before is not None else len(order)
        ahead = [number for number in order[:until] if number not in taken]
        new = [*ahead, *moved, *(number for number in order[until:] if number not in taken)]
        if new == order:
            return
        self._entries = {number: self._entries[number] for number in new}
        self._sorted = None
        self._edits += 1
        if not self.shuffled:
            del self._way[self._here + 1:]

    @property
    def stand(self) -> tuple[Round, list[int], int]:
        """Where it stands and how it came there. ``go_back_to`` has it stand there again."""
        return self._round, list(self._way), self._here

    def go_back_to(self, stand: tuple[Round, list[int], int]) -> None:
        turn, self._way, self._here = stand
        if turn is not self._round:
            self._set_round(turn)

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
        last = self._way[-1]
        if self._coming is None or self._coming[:2] != (self._round, last):      # made once, for it is work in a great queue
            turn = Round(self._round.seed, self._round.number + 1)
            ranks = self._ranks(turn)
            if len(ranks) > 1 and min(ranks, key=ranks.__getitem__) == last:     # not the same one twice in a row
                turn = replace(turn, start=(ranks[last] + 1) % _WHOLE)
                ranks = self._ranks(turn)
            self._coming = self._round, last, turn, sorted(ranks, key=ranks.__getitem__)
        *_, turn, order = self._coming
        return self._entries[order[0]], turn

    def _in_order(self) -> list[int]:
        if self._sorted is None:
            if self.shuffled and self._coming and self._coming[2] is self._round:       # it was made before its turn
                self._order, self._coming = self._coming[3], None
            elif self.shuffled:
                ranks = self._ranks(self._round)
                self._order = sorted(ranks, key=ranks.__getitem__)
            else:
                self._order = list(self._entries)
            self._sorted = {number: place for place, number in enumerate(self._order)}
        return self._order

    def _ranks(self, turn: Round) -> dict[int, int]:
        """Where each entry stands in this round. A song that is there twice has two places, by which of the two it is."""
        ranks, late = {}, {number: place for place, number in enumerate(turn.late, _WHOLE)}
        begin = hashlib.blake2b(f"{turn.seed}.{turn.number}.".encode("ascii"), digest_size=8)
        for entry in self._entries.values():
            own = begin.copy()
            own.update(f"{entry.twin}.{_identity(entry.song)}".encode("utf-8", "surrogatepass"))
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
        return self.name, self._last, self._edits, self.repeat, self.shuffled, self._round

    # kept -------------------------------------------------------------------------------------------------------------------
    def record(self) -> dict[str, Any]:
        """All of it but the current entry, which changes more often and is kept apart."""
        turn = self._round
        return {
            "name": self.name, "source": list(self.source), "last": self._last, "repeat": self.repeat, "shuffled": self.shuffled,
            "round": [turn.seed, turn.number, turn.start, list(turn.late)],
            "entries": [[entry.number, entry.song.path, entry.song.library, entry.twin] for entry in self._entries.values()],
        }

    def restore(self, record: dict[str, Any], current: int | None) -> None:
        """What ``record`` gave, and the entry that was the current one then. Raises for anything else, and changes nothing."""
        entries, twins = {}, {}
        for number, path, library, twin in record["entries"]:
            if not (type(number) is int and 0 < number <= record["last"] and number not in entries and isinstance(path, str)
                    and isinstance(library, str | None) and type(twin) is int and twin > 0):
                raise ValueError(f"no entry of a queue: {number!r}")
            entry = entries[number] = Entry(number, Song(path, library), twin)
            twins[_identity(entry.song)] = max(twin, twins.get(_identity(entry.song), 0))
        name, (kind, value), repeat = record["name"], record["source"], record["repeat"]
        seed, number, start, late = record["round"]
        if not (isinstance(name, str) and name and isinstance(kind, str) and isinstance(value, str) and repeat in REPEATS
                and all(type(one) is int for one in (seed, number, start, *late))):
            raise ValueError("no queue")
        self.name, self.source, self.repeat, self.shuffled = name, (kind, value), repeat, bool(record["shuffled"])
        self._entries, self._last, self._twins, self._edits = entries, record["last"], twins, 0
        self._set_round(Round(seed, number, start, tuple(late)))
        self._way, self._here = [], 0
        if entries:
            self._begin_at(current if current in entries else self._in_order()[0])
