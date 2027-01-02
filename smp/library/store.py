"""The library's store: one thread that writes, one that reads, and whoever asks is never made to wait for a disk.

    store = Store(folder, LIBRARY, DERIVED, deliver=process.post, told=on_fault)
    store.open(then)                                        # then(Answer): what was opened, or why not
    store.ask(lambda library: library.execute(...).fetchall(), then)
    store.write("heart", lambda library: library.execute(...), then, songs=(song,))
    store.write_and_wait("scan", piece, songs=batch, edition=edition)        # the scanner's own thread alone
    store.close()

An act is put in a row and answered by a call, which ``deliver`` brings to the thread of the caller: ``then(Answer(value, fault))``,
where one of the two is None. ``told(fault)`` hears by itself when something is wrong with the library as a whole (its drive is
full or gone, its file is damaged, some work of ours was stopped), and ``told(None)`` when it is well again. After "other" it is
another library than the one that was opened: ``open`` again says which.

* **One connection writes and cuts the journal, and no other ever does:** in our SQLite (3.50.4) two that do so at the same
  instant can spoil a file (https://www.sqlite.org/wal.html, 11). The reading one cannot write.
* **The listener's hand goes first.** What a scan brings comes in small pieces, each a transaction of its own, and between two of
  them goes whatever a hand did meanwhile. A piece is a few hundred songs.
* **What a hand did is not given up as long as we run.** With the drive full or gone or the file held it stays first in the row and
  is tried again until it is written; its caller hears nothing until then, ``told`` at once. If the store closes before, ``told``
  hears how many were lost. Work that nobody waits for is refused instead, and its maker stops.
* **Trouble is met by opening anew.** A drive that went and came back leaves connections and a lock that are dead and look alive.
  So after an error of the disk the store lets go of all, lock included, takes the lock again and opens again, by itself and with
  longer and longer waits; ``open`` from outside, when the system says that a drive has come, is tried at once. "Damaged" is said
  only of a file that was opened anew and read through.
* **An act belongs to the library it was given for.** After a copy was given back a number may be another song's: what was asked
  for before the caller heard of the other library is answered "other" and not done.
* **What is on the disk when:** a transaction is whole or not there, also after a kill, and is kept when our program dies. After
  a cut in the power the last ones may be missing, except those of an event that says ``flush``: these are on the disk when they
  are answered (50 ms on a hard disk). The journal is flushed before each cut and the file after it, by SQLite; a file that takes
  another's place is flushed before it does (``files.py``).
* **A reader that stays at an old moment keeps the journal from being cut.** So a question has an end: its cursors are closed when
  its function returns, and after ``QUESTION_S`` it is stopped. Above ``JOURNAL_MOST`` only the hand writes until the cut is done.

The threads are no reason for Python to stay: where nobody closed the store, its end is asked for when Python leaves, and what a
hand did is written first. They are threads of their own and no tasks of a pool, because each holds its connection as long as it
lives.
"""
from __future__ import annotations

import atexit
import shutil
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable, Collection, Hashable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from core.logging.logger import get_logger
from core.utils.file_locks import system_lock
from smp.library import files
from smp.library.files import PASSING, Fault, Form, Opened, Refused
from smp.library.writes import EVENTS, MB, Brake, Event, Journal

logger = get_logger(__name__)

#: The journal is cut when it is so long, and when nothing was written for a moment. Each cut costs a hard disk one or two
#: seconds, so a scan makes few of them.
JOURNAL_CUT, QUIET_CUT, QUIET_S = 64 * MB, 4 * MB, 2.0
#: So long it never becomes by work that nobody waits for.
JOURNAL_MOST = 256 * MB
#: No list takes so long. One that does is stopped, or the journal grows behind it.
QUESTION_S = 10.0
#: Between two tries of what could not be done, the last one again and again. Work that nobody waits for tries so many times.
AGAIN_S, OTHERS_TRY = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0), 6
#: With less room on the drive only the hand writes: our own journal shall not take the last of it.
ROOM_LEFT = 200 * MB
#: After a cut that failed the next one waits so long: the drive is full, or gone.
CUT_AGAIN_S = 60.0
#: How long Python waits for the last write when nobody closed the store.
LAST_S = 10.0


class Answer(NamedTuple):
    value: Any = None
    fault: Fault | None = None


class _Act(NamedTuple):
    do: Callable[..., Any]
    then: Callable[[Answer], None] = lambda _: None
    event: str = ""                                     # a row of EVENTS: ``do`` gets a connection inside a transaction
    songs: Collection[Hashable] = ()
    soon: bool = True                                   # somebody waits for it
    edition: str = ""                                   # of the library it was given for; empty: whichever
    again: bool = False                                 # a question that met a fault which was looked into meanwhile


class _Reading(sqlite3.Connection):
    """Remembers its cursors: one that is left half read would hold the journal at that moment for as long as it lives."""

    def __init__(self, *args: Any, **more: Any) -> None:
        self._cursors: list[sqlite3.Cursor] = []
        super().__init__(*args, **more)

    def cursor(self, *args: Any, **more: Any) -> sqlite3.Cursor:
        self._cursors.append(cursor := super().cursor(*args, **more))
        return cursor

    def execute(self, *args: Any) -> sqlite3.Cursor:    # the one of sqlite3 makes its cursor without asking us
        return self.cursor().execute(*args)

    def let_go(self) -> None:
        while self._cursors:
            self._cursors.pop().close()


class _Lane(threading.Thread):
    """A thread and its row with two ends: what somebody waits for goes before what nobody does."""

    def __init__(self, name: str, go: Callable[[], None]) -> None:
        super().__init__(name=name, daemon=True)
        self._go, self._soon, self._later = go, deque[_Act](), deque[_Act]()
        self._some, self.ending = threading.Condition(), False

    def run(self) -> None:
        self._go()

    def give(self, act: _Act) -> bool:
        with self._some:
            if self.ending:
                return False
            (self._soon if act.soon else self._later).append(act)
            self._some.notify_all()
            return True

    def take(self, seconds: float | None = None) -> _Act | None:
        """The next act. None: nothing came in this time, or the end has come and nothing is left."""
        with self._some:
            self._some.wait_for(lambda: self._soon or self._later or self.ending, seconds)
            row = self._soon or self._later
            return row.popleft() if row else None

    def called(self) -> bool:
        """Somebody waits for the next act."""
        return bool(self._soon) or self.ending

    def rest(self, seconds: float) -> _Act | None:
        """So long, or until the end comes, or an act about the files themselves, which need not wait behind what cannot be written."""
        with self._some:
            self._some.wait_for(lambda: self.ending or any(not act.event for act in self._soon), seconds)
            found = next((act for act in self._soon if not act.event), None)
            if found is not None:
                self._soon.remove(found)
            return found

    def end(self) -> None:
        with self._some:
            self.ending = True
            self._some.notify_all()


class Store:
    """The two files of one folder. Another store on the same folder, in this process or another, is refused ("open")."""

    def __init__(self, folder: Path, library: Form, derived: Form, *, deliver: Callable[[Callable[[], None]], Any],
                 told: Callable[[Fault | None], None], known: bool = False, app: str = "") -> None:
        """``known``: a library was here before, so that an empty folder is a loss and no beginning. ``app``: our program and its
        version, kept beside each step of the form."""
        self._folder = Path(folder).absolute()
        files.refuse_a_real_place(self._folder)
        self._library, self._derived = library, derived
        self._deliver, self._on_fault, self._known, self._app = deliver, told, known, app
        self._paths = {"library": self._folder / library.file, "derived": self._folder / derived.file}
        self._opened: Opened | None = None              # what was opened last, also while it cannot be had
        self._is_open = False
        self._heard = ""                                # the edition of the library that the caller knows
        self._fault: Fault | None = Refused("shut").fault                   # why the library cannot be written
        self._tries, self._lost, self._hopeless = 0, 0, False
        self._told_kind = ""                                                # what ``told`` heard last
        self._on_closed: Callable[[], None] | None = None
        self._brake = Brake(lambda which: files.size(self._paths[which]) + files.size(f"{self._paths[which]}-wal"))
        # Of the thread that writes:
        self._writing: dict[str, sqlite3.Connection] = {}
        self._journals: dict[str, Journal] = {}
        self._lock: Any = None
        self._resting = False
        self._no_cut_before = 0.0
        # Of the one that reads:
        self._reading: _Reading | None = None
        self._until, self._gives_way = 0.0, False
        self._writer, self._reader = _Lane("library writes", self._write_all), _Lane("library reads", self._read_all)
        self._writer.start()
        self._reader.start()
        atexit.register(self._leave)

    # -- What is asked of it: any thread, and it returns at once -------------------------------------------------------

    def open(self, then: Callable[[Answer], None]) -> None:
        """Also to try again after a refusal. Answers with ``Opened``."""
        self._give(self._writer, _Act(self._open, self._bring_library(then)))

    def write(self, event: str, piece: Callable[[sqlite3.Connection], Any], then: Callable[[Answer], None] | None = None, *,
              songs: Collection[Hashable] = ()) -> None:
        """``piece`` gets the connection of the event's file inside a transaction and is done again from its beginning if that
        fails, so it changes nothing else. ``event`` is a row of ``writes.EVENTS``; ``songs``: what it is about, any names."""
        self._give(self._writer, _Act(piece, self._bring(then), event, songs, EVENTS[event].hand, self._heard))

    def write_and_wait(self, event: str, piece: Callable[[sqlite3.Connection], Any], *, songs: Collection[Hashable],
                       edition: str) -> Answer:
        """For the thread that scans or measures: it goes on when its piece is written, so none pile up. A fault is its end.
        ``songs`` are named by what stays the same if the work begins again (a path, never a new number), or a circle is not seen;
        ``edition``: of the library when the work began (``Opened``)."""
        if EVENTS[event].hand:
            raise ValueError(f"{event} is the listener's: nobody waits for a disk with it")
        if threading.current_thread() in (self._writer, self._reader):
            raise ValueError("a thread of the store would wait for itself")
        over, answers = threading.Event(), []
        self._give(self._writer, _Act(piece, lambda answer: (answers.append(answer), over.set()), event, songs, False, edition))
        over.wait()
        return answers[0]

    def ask(self, question: Callable[[sqlite3.Connection], Any], then: Callable[[Answer], None]) -> None:
        """``question`` gets a connection that cannot write: ``library.db``, with the other file as ``derived``. All it reads is
        of one moment. It returns what it found, not a cursor. It waits for nothing but SQLite: behind a question that waits for
        another thread every other one stands still, and the end too. What takes longer than ``QUESTION_S`` in SQLite is stopped."""
        self._give(self._reader, _Act(partial(self._of_one_moment, question), self._bring(then), edition=self._heard))

    def copy_now(self, then: Callable[[Answer], None]) -> None:
        """A copy before something big. What is to come after it is asked for in ``then``."""
        self._give(self._reader, _Act(partial(self._copy, "before", "kept"), self._bring(then)))

    def copies(self, then: Callable[[Answer], None]) -> None:
        """What can be given back, and what each copy lacks: see ``files.offers``. Also of a library that was refused."""
        self._give(self._reader, _Act(partial(files.offers, self._folder, self._library), self._bring(then)))

    def give_back(self, copy: files.Copy | None, then: Callable[[Answer], None]) -> None:
        """The copy takes the library's place, or an empty one for None, and is opened. The one before is kept."""
        change = partial(files.give_back, self._folder, self._library, copy and copy.path, self._app)
        self._give(self._writer, _Act(partial(self._exchange, "renew", change), self._bring_library(then)))

    def upkeep(self, then: Callable[[Answer], None] | None = None) -> None:
        """Nobody is there: the weekly copy, and the empty pages are given back. Each only when it is due, and given up when
        somebody asks for something. Answers with the events that took place."""
        def rewrite(copied: Answer) -> None:
            self._give(self._writer, _Act(self._rewrite, lambda rewritten: self._bring(then)(
                Answer([*(copied.value or ()), *(rewritten.value or ())], copied.fault or rewritten.fault)), soon=False))

        self._give(self._reader, _Act(self._copy_if_due, rewrite, soon=False))

    def close(self, then: Callable[[], None] | None = None) -> None:
        """What a hand did is written, the rest is refused, the files are shut. ``then`` is called when that is over."""
        self._on_closed = then or self._on_closed
        self._reader.end()
        self._writer.end()

    def wait_closed(self, seconds: float) -> bool:
        """For the end of the process alone."""
        self._writer.join(seconds)
        return not self._writer.is_alive()

    def _leave(self) -> None:
        self.close()
        if not self.wait_closed(LAST_S):
            logger.warning("[LIBRARY] the drive has not taken the last writes within %.0f s", LAST_S)

    # -- Between the threads -------------------------------------------------------------------------------------------

    def _give(self, lane: _Lane, act: _Act) -> None:
        if not lane.give(act):
            act.then(Answer(fault=Refused("closed").fault))

    def _hand_over(self, call: Callable[[], None]) -> None:
        try:
            self._deliver(call)
        except Exception:                               # the caller's fault ends no thread of ours
            logger.exception("[LIBRARY] an answer could not be brought")

    def _bring(self, then: Callable[[Answer], None] | None) -> Callable[[Answer], None]:
        return lambda answer: self._hand_over(partial(then, answer)) if then else None

    def _bring_library(self, then: Callable[[Answer], None]) -> Callable[[Answer], None]:
        """From the moment in which the caller hears of a library its acts are meant for that one."""
        def hear(answer: Answer) -> None:
            if answer.value:
                self._heard = answer.value.edition
            then(answer)
        return self._bring(hear)

    def _say(self, fault: Fault | None) -> None:
        """To ``told``, once for each change."""
        if (kind := fault.kind if fault else "") != self._told_kind:
            self._told_kind = kind
            self._hand_over(partial(self._on_fault, fault))

    def _do(self, act: _Act) -> Answer:
        """An act that is no transaction."""
        try:
            return Answer(act.do())
        except Exception as error:
            return Answer(fault=self._fault_of(error))

    def _fault_of(self, error: Exception) -> Fault:
        fault = files.fault_of(error, self._folder)
        if fault.kind == "failed":
            logger.error("[LIBRARY] an act failed in %s", _where(error))
        return fault

    # -- The thread that writes ----------------------------------------------------------------------------------------

    def _write_all(self) -> None:
        """Nothing that goes wrong in one act ends this thread: behind it stand all others, the end too."""
        while True:
            act = self._writer.take(self._pause())
            if act is None and self._writer.ending:
                break
            answer = None
            try:
                if act is not None:
                    answer = self._piece(act) if act.event else self._do(act)
                elif self._ails():
                    self._again()
                self._cut(JOURNAL_CUT if act else QUIET_CUT)
            except Exception as error:
                logger.error("[LIBRARY] what nobody expected: %s", _where(error))
                answer = answer or Answer(fault=Refused("failed").fault)
                self._say(Refused("failed").fault)
                self._is_open = False                   # opened anew before the next act
            if act is not None:
                act.then(answer)
        self._shut()

    def _ails(self) -> bool:
        """It was open, and is not now, for a reason that may pass."""
        return not self._is_open and self._opened is not None and (self._fault is None or self._fault.kind in (*PASSING, "open", "missing"))

    def _pause(self) -> float | None:
        """So long it waits for the next act before it does something by itself."""
        if self._ails():
            return _wait(self._tries)
        return QUIET_S if self._longest() > QUIET_CUT and time.monotonic() >= self._no_cut_before else None

    def _again(self) -> Fault | None:
        """Lets go of everything, lock included, and opens it anew. Why not, if that fails."""
        self._tries += 1
        edition = self._opened.edition if self._opened else ""
        with self._reader_rests():
            self._is_open = False
            try:
                self._open()
            except Refused:
                if self._tries > 4 or self._fault.kind not in PASSING:
                    self._say(self._fault)
                return self._fault
        if self._opened.edition != edition:
            self._say(Refused("other").fault)
        return None

    def _piece(self, act: _Act) -> Answer:
        """One act on a file, again and again while it may still succeed."""
        event, looked, tries = EVENTS[act.event], False, 0
        if event.hand and self._hopeless:               # at the end, and the one before could not be written either
            self._lost += 1
            return Answer(fault=Refused("lost", self._folder, 1).fault)
        while True:
            fault = self._again() if self._ails() else None
            answer = Answer(fault=fault) if fault else self._try(act, event)
            if answer.fault is None:
                if self._told_kind in PASSING and not (self._told_kind == "full" and self._little_room()):
                    self._say(None)
                return answer
            kind = answer.fault.kind
            if kind == "broken" and self._is_open and not self._fault and not looked:
                looked = True
                self._look_into()
                continue
            if kind not in PASSING or self._opened is None or not event.hand and self._is_open and event.file not in self._writing:
                return answer
            if self._writer.ending:
                if event.hand:
                    self._hopeless, self._lost = True, self._lost + 1
                    return Answer(fault=Refused("lost", self._folder, 1).fault)
                return answer
            if kind == "full" or tries >= 4:
                self._say(answer.fault)
            if not event.hand and (kind == "full" or tries >= OTHERS_TRY):
                return answer
            if kind in ("disk", "away"):
                self._is_open = False
            elif kind == "full":
                self._cut(0)                            # gives back what the journal holds, and the next try needs no longer one
            tries += 1
            if (other := self._writer.rest(_wait(tries - 1))) is not None:
                other.then(self._do(other))
                tries = 0

    def _why_not(self, act: _Act, event: Event) -> Fault | None:
        if not self._is_open or self._fault and event.file == "library":
            return self._fault or Refused("shut").fault
        if act.edition and act.edition != self._opened.edition:
            return Refused("other").fault
        if event.file not in self._writing:
            return Refused("held", self._folder).fault
        if event.hand:
            return None
        if self._writer.ending:
            return Refused("closed").fault
        if act.event in self._brake.stopped:
            return Refused("stopped").fault
        if self._little_room():
            return Refused("full", self._folder).fault
        if self._longest() > JOURNAL_MOST:
            self._cut(0)
            if self._longest() > JOURNAL_MOST:          # a question still holds it
                return Refused("held", self._folder).fault
        return None

    def _little_room(self) -> bool:
        try:
            return shutil.disk_usage(self._folder).free < ROOM_LEFT
        except OSError:
            return False                                # the write itself will say what is wrong

    def _try(self, act: _Act, event: Event) -> Answer:
        if (fault := self._why_not(act, event)) is not None:
            return Answer(fault=fault)
        connection, answer = self._writing[event.file], None
        try:
            if event.flush:
                connection.execute("PRAGMA synchronous=FULL")
            try:
                connection.execute("BEGIN IMMEDIATE")
                value = act.do(connection)
                connection.execute("COMMIT")
                answer = Answer(value)
            finally:
                if connection.in_transaction:           # a full drive has undone it already
                    connection.execute("ROLLBACK")
                if event.flush:
                    connection.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.Error as error:
            answer = answer or Answer(fault=self._fault_of(error))
        except Exception as error:                      # the piece's own fault, and no disk's: once more would not help
            logger.error("[LIBRARY] %s failed in %s", act.event, _where(error))
            answer = Answer(fault=Refused("failed").fault)
        journal = self._journals[event.file]
        self._charge(act.event, journal.written(act.event, answer.fault is None), act.songs)
        if journal.torn:
            self._cut(0)
        return answer

    def _charge(self, event: str, bytes_: int, songs: Collection[Hashable] = ()) -> None:
        if self._brake.charge(event, bytes_, songs):
            self._say(Refused("stopped").fault)

    def _longest(self) -> int:
        return max((journal.bytes for journal in self._journals.values()), default=0)

    def _cut(self, above: int) -> None:
        """Puts each journal that is longer into its file. A hand that waits goes first, unless it grows too long."""
        for which, journal in self._journals.items() if self._is_open else ():
            if journal.bytes > above and (not self._writer.called() or self._writer.ending or journal.bytes > 2 * above):
                try:
                    for event, bytes_ in journal.cut(self._writing[which]).items():
                        self._charge(event, bytes_)
                except (sqlite3.Error, OSError) as error:               # nothing is lost: it is still in the journal
                    self._no_cut_before = time.monotonic() + CUT_AGAIN_S
                    kind = self._fault_of(error).kind
                    if kind in ("disk", "away"):
                        self._is_open = False
                    return self._look_into() if kind == "broken" else None

    def _open(self, locked: bool = False) -> Opened:
        """``locked``: the lock was taken a moment ago and stays. Else it is taken anew: one from before may have lain on a drive
        that is gone, and then it keeps nobody out."""
        if self._is_open:
            return self._opened
        with self._reader_rests():
            self._let_go()
            if not locked:
                self._unlock()
            try:
                files.refuse_a_real_place(self._folder)             # asked each time: a junction may have come between
                files.check_place(self._folder, self._known)
                self._take_the_lock()
                opened = files.bring(self._folder, self._library, known=self._known, app=self._app)
                derived = files.bring_derived(self._folder, self._derived, opened.edition, self._app)
                self._paths["derived"] = self._folder / (derived or self._derived.file)
                for which in (*(("library",) if opened.writes else ()), *(("derived",) if derived else ())):
                    self._journals[which] = Journal(self._paths[which])
                    self._writing[which] = files.connect(self._paths[which])
                    self._journals[which].begin()
                if derived:
                    files.same_edition(self._writing["derived"], self._derived, opened.edition)
            except Exception as error:
                self._let_go()
                fault = self._fault_of(error)
                if fault.kind == "full":                # nothing is open, so nothing can be kept until there is room
                    fault = Refused("room", self._folder, 2 * files.size(self._paths["library"]) + 1_000_000).fault
                elif fault.kind == "missing" and self._opened is not None:
                    fault = Refused("away", self._folder).fault             # it was there when we looked last: its drive is not
                self._fault = fault
                raise Refused(fault) from error
        self._known, self._opened, self._is_open, self._tries = True, opened, True, 0
        self._fault = None if opened.writes else Refused("newer_reads").fault
        if files.damage(self._paths["library"]).exists():
            self._judge()                               # as long as it takes: the last time a page of it was damaged
        if self._fault or self._told_kind != "full":
            self._say(self._fault)
        self._charge("renew", opened.made)
        if not opened.whole:
            logger.info("[LIBRARY] the last end was none: the file is looked through in quiet moments")
            self._look_through(None)
        return opened

    def _take_the_lock(self) -> None:
        """Held as long as the store lives, and the system lets go of it with the process."""
        if self._lock is None:
            lock = system_lock(self._folder / "library.lock", 0.5)
            try:
                lock.__enter__()
            except TimeoutError:
                raise Refused("open") from None
            self._lock = lock

    def _unlock(self) -> None:
        lock, self._lock = self._lock, None
        if lock is not None:
            try:
                lock.__exit__(None, None, None)
            except OSError:                             # the drive is gone, and the lock with it
                pass

    def _let_go(self) -> None:
        self._is_open = False
        for which, connection in self._writing.items():
            self._journals[which].shut(connection)
        self._writing.clear()
        self._journals.clear()

    @contextmanager
    def _reader_rests(self) -> Iterator[None]:
        """Meanwhile the reader has shut the files and does nothing."""
        if self._resting:
            yield
            return
        go, rested = threading.Event(), threading.Event()

        def rest() -> None:
            self._stop_reading()
            rested.set()
            go.wait()

        if self._reader.give(_Act(rest)):
            rested.wait()
        else:
            self._reader.join(LAST_S)
        self._resting = True
        try:
            yield
        finally:
            self._resting = False
            go.set()

    def _exchange(self, event: str, change: Callable[[Callable[[int], None]], None]) -> Opened:
        """Reader and writer let go of the files, ``change`` puts another in the place of one, and all is opened again: the new
        one, or the old one if there was no change. If it is held just then, that is waited for: nobody else would open it."""
        refused, locked = None, False
        with self._reader_rests():
            try:
                self._let_go()
                self._unlock()
                files.refuse_a_real_place(self._folder)             # asked each time: a junction may have come between
                files.check_place(self._folder, self._known)
                self._take_the_lock()
                locked = True
                change(partial(self._charge, event))
            except Exception as error:
                refused = error
            self._tries = 0
            while True:
                try:
                    opened = self._open(locked)
                    break
                except Refused:
                    locked = False
                    if refused is not None or self._fault.kind not in PASSING or self._writer.ending:
                        break
                    if self._tries >= 4:
                        self._say(self._fault)
                self._tries += 1
                if (other := self._writer.rest(_wait(self._tries - 1))) is not None:
                    other.then(self._do(other))
        if refused is not None:
            raise refused
        if not self._is_open:
            raise Refused(self._fault)
        return opened

    def _rewrite(self) -> list[str]:
        if not self._is_open or self._fault or "rewrite" in self._brake.stopped or not files.rewrite_is_due(self._writing["library"]):
            return []
        give_way = lambda: self._writer.called() or self._reader.called()               # noqa: E731
        self._exchange("rewrite", lambda wrote: files.rewrite(self._folder, self._library, give_way, wrote))
        return ["rewrite"]

    def _look_into(self) -> None:
        """SQLite said that a page cannot be right, or a drive gave an error. All is opened anew, and only what is bad then is bad:
        derived.db is begun again, what can be made again in the library is made again, and about the rest the listener decides."""
        if self._again() is None:
            self._judge()

    def _judge(self) -> None:
        with self._reader_rests():
            if "derived" in self._writing and files.bad_tables(self._paths["derived"]):
                derived = self._derived._replace(file=self._paths["derived"].name)
                self._journals.pop("derived").shut(self._writing.pop("derived"))
                files.anew_if_broken(Refused("broken"), self._folder, derived, self._opened.edition, self._app)
                self._is_open = False
                self._open(locked=True)
            library = self._paths["library"]
            mark, bad = files.damage(library), files.bad_tables(library)
            if bad and "library" in self._writing and files.made_again(self._writing["library"], self._library, bad):
                logger.warning("[LIBRARY] %d tables that can be made again were damaged, and were", len(bad))
                self._charge("renew", self._journals["library"].written("renew"))
                bad = []
            if not bad:
                mark.unlink(missing_ok=True)
                return
            mark.touch()
        self._fault = Refused("broken").fault
        self._say(self._fault)

    def _shut(self) -> None:
        for act in (partial(self._reader.join, LAST_S), partial(self._cut, 0), self._let_go, self._unlock):
            try:                                        # SQLite removes the journals with the last connection
                act()
            except Exception as error:
                logger.error("[LIBRARY] at the end: %s", _where(error))
        if self._lost:
            logger.warning("[LIBRARY] %d acts of the listener's were not written", self._lost)
            self._say(Refused("lost", self._folder, self._lost).fault)
        logger.info("[LIBRARY] closed. Written since the start: %s", self._brake.summary())
        atexit.unregister(self._leave)
        if self._on_closed is not None:
            self._hand_over(self._on_closed)

    # -- The thread that reads -----------------------------------------------------------------------------------------

    def _read_all(self) -> None:
        while (act := self._reader.take()) is not None:
            self._gives_way, self._until = not act.soon, time.monotonic() + QUESTION_S
            if act.edition and self._is_open and act.edition != self._opened.edition:
                answer = Answer(fault=Refused("other").fault)
            else:
                answer = self._do(act)
            if answer.fault and answer.fault.kind in ("broken", "disk", "away") and self._is_open:
                self._stop_reading()                    # the one that writes looks into it, and then the question is asked once more
                if not act.again and self._fault is None and self._writer.give(
                        _Act(self._look_into, lambda _, act=act: self._reader.give(act._replace(again=True)) or act.then(answer))):
                    continue
            act.then(answer)
        self._stop_reading()

    def _stop_reading(self) -> None:
        if self._reading is not None:
            self._reading.let_go()
            self._reading.close()
            self._reading = None

    def _the_reading(self) -> _Reading:
        if self._reader.ending or not self._is_open:
            raise Refused("closed" if self._reader.ending else self._fault or "shut")
        if self._reading is None:
            reading = files.connect(self._paths["library"], "ro", _Reading)
            if "derived" in self._writing:
                reading.execute("ATTACH ? AS derived", (f"{self._paths['derived'].as_uri()}?mode=ro",))
            else:                                       # it cannot be had: a question finds its tables, with nothing in them
                reading.execute("ATTACH ':memory:' AS derived")
                reading.deserialize(files.empty(self._derived), name="derived")
            reading.set_progress_handler(self._enough, 20_000)
            reading.let_go()
            self._reading = reading
        return self._reading

    def _enough(self) -> bool:
        """SQLite asks between its steps whether to stop."""
        return time.monotonic() > self._until or self._reader.ending or self._gives_way and self._reader.called()

    def _of_one_moment(self, question: Callable[[sqlite3.Connection], Any]) -> Any:
        reading = self._the_reading()
        try:
            reading.execute("BEGIN")
            return question(reading)
        finally:
            reading.let_go()
            if reading.in_transaction:
                reading.execute("ROLLBACK")
                reading.let_go()

    def _copy(self, why: str, event: str) -> Path:
        reading, self._until = self._the_reading(), float("inf")
        return files.copy(reading, self._folder, why, partial(self._charge, event))

    def _copy_if_due(self) -> list[str]:
        if "copy" in self._brake.stopped or not files.copy_is_due(self._the_reading(), self._folder, self._library):
            return []
        self._copy("week", "copy")
        return ["copy"]

    def _look_through(self, tables: list[str] | None, tries: int = 0) -> None:
        """One table after the other, each between two questions, and only after an end that was none. A table that cannot be looked
        through in time, or is always interrupted, is passed over after three tries."""
        def look(reading: sqlite3.Connection) -> list[str]:
            if tables is None:
                return [name for name, in reading.execute("SELECT name FROM sqlite_schema WHERE type = 'table' AND rootpage > 0")]
            if files.one(reading, 'PRAGMA quick_check("{}")'.format(tables[0].replace('"', '""'))) != "ok":
                raise Refused("broken")
            return tables[1:]

        def go_on(answer: Answer) -> None:
            if answer.fault and answer.fault.kind == "slow":
                self._look_through(tables, tries + 1) if tries < 2 else self._look_through(tables and tables[1:])
            elif answer.value:
                self._look_through(answer.value)

        if tables is None or tables:
            self._reader.give(_Act(partial(self._of_one_moment, look), go_on, soon=False))


def _wait(tries: int) -> float:
    return AGAIN_S[min(tries, len(AGAIN_S) - 1)]


def _where(error: BaseException) -> str:
    """The last place in it, and its type: its words may hold a title or a path."""
    trace, place = error.__traceback__, ""
    while trace is not None:
        place, trace = f"{Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}", trace.tb_next
    return f"{place} ({type(error).__name__})"
