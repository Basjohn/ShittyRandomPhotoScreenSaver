"""The library's store: one thread that writes, one that reads, and whoever asks is never made to wait for a disk.

    store = Store(folder, LIBRARY, DERIVED, deliver=process.post, told=on_fault)
    store.open(then)                                        # then(Answer): what was opened, or why not
    store.ask(lambda library: library.execute(...).fetchall(), then)
    store.write("heart", lambda library: library.execute(...), then, songs=(song,))
    store.write_and_wait("scan", piece, songs=batch)        # the scanner's own thread alone
    store.close()

An act is put in a row and answered by a call, which ``deliver`` brings to the thread of the caller: ``then(Answer(value, fault))``,
where one of the two is None. ``told(fault)`` hears by itself when something is wrong with the library as a whole (its drive is
full or gone, its file is damaged, some work of ours was stopped), and ``told(None)`` when it is well again.

* **One connection writes and cuts the journal, and no other ever does:** in our SQLite (3.50.4) two that do so at the same
  instant can spoil a file (https://www.sqlite.org/wal.html, 11). The reading one cannot write.
* **The listener's hand goes first.** What a scan brings comes in small pieces, each a transaction of its own, and between two of
  them goes whatever a hand did meanwhile. A piece is a few hundred songs.
* **What a hand did is never given up.** With the drive full or the file held it stays first in the row and is tried again until
  it is written or the store closes; its caller hears nothing until then, ``told`` at once. Work that nobody waits for is refused
  instead, and its maker stops.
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
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable, Collection, Hashable
from contextlib import closing
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from core.logging.logger import get_logger
from core.utils.file_locks import system_lock
from smp.library import files
from smp.library.files import Fault, Form, Opened, Refused
from smp.library.writes import EVENTS, MB, Brake, Event, Journal

logger = get_logger(__name__)

#: The journal is cut when it is so long, and when nothing was written for a moment. Each cut costs a hard disk one or two
#: seconds, so a scan makes few of them.
JOURNAL_CUT, QUIET_CUT, QUIET_S = 64 * MB, 4 * MB, 2.0
#: So long it never becomes by work that nobody waits for.
JOURNAL_MOST = 256 * MB
#: No list takes so long. One that does is stopped, or the journal grows behind it.
QUESTION_S = 10.0
#: Between two tries of what could not be written. The last one goes on.
AGAIN_S = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0)
#: Faults that pass by themselves or by the listener's hand, so that the same act may well succeed the next time.
PASSING = frozenset(("full", "held", "disk", "away"))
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

    def rest(self, seconds: float) -> None:
        """So long, or until the end comes."""
        with self._some:
            self._some.wait_for(lambda: self.ending, seconds)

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
        self._opened: Opened | None = None
        self._fault: Fault | None = Refused("closed").fault                 # why the library cannot be written
        self._told_kind = ""                                                # what ``told`` heard last
        self._on_closed: Callable[[], None] | None = None
        self._brake = Brake(lambda which: files.size(self._paths[which]))
        # Of the thread that writes:
        self._writing: dict[str, sqlite3.Connection] = {}
        self._journals: dict[str, Journal] = {}
        self._lock: Any = None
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
        self._give(self._writer, _Act(self._open, self._bring(then)))

    def write(self, event: str, piece: Callable[[sqlite3.Connection], Any], then: Callable[[Answer], None] | None = None, *,
              songs: Collection[Hashable] = ()) -> None:
        """``piece`` gets the connection of the event's file inside a transaction and is done again from its beginning if that
        fails, so it changes nothing else. ``event`` is a row of ``writes.EVENTS``; ``songs``: what it is about, any names."""
        self._give(self._writer, _Act(piece, self._bring(then), event, songs, EVENTS[event].hand))

    def write_and_wait(self, event: str, piece: Callable[[sqlite3.Connection], Any], *, songs: Collection[Hashable] = ()) -> Answer:
        """For the thread that scans or measures: it goes on when its piece is written, so none pile up. A fault is its end."""
        if EVENTS[event].hand:
            raise ValueError(f"{event} is the listener's: nobody waits for a disk with it")
        over, answers = threading.Event(), []
        self._give(self._writer, _Act(piece, lambda answer: (answers.append(answer), over.set()), event, songs, False))
        over.wait()
        return answers[0]

    def ask(self, question: Callable[[sqlite3.Connection], Any], then: Callable[[Answer], None]) -> None:
        """``question`` gets a connection that cannot write: ``library.db``, with the other file as ``derived``. All it reads is
        of one moment. It returns what it found, not a cursor."""
        self._give(self._reader, _Act(partial(self._of_one_moment, question), self._bring(then)))

    def copy_now(self, then: Callable[[Answer], None]) -> None:
        """A copy before something big. What is to come after it is asked for in ``then``."""
        self._give(self._reader, _Act(partial(self._copy, "before"), self._bring(then)))

    def copies(self, then: Callable[[Answer], None]) -> None:
        """What can be given back, and what each copy lacks: see ``files.offers``. Also of a library that was refused."""
        self._give(self._reader, _Act(partial(files.offers, self._folder, self._library), self._bring(then)))

    def give_back(self, copy: files.Copy | None, then: Callable[[Answer], None]) -> None:
        """The copy takes the library's place, or an empty one for None, and is opened. The one before is kept."""
        change = partial(files.give_back, self._folder, self._library, copy and copy.path, self._app)
        self._give(self._writer, _Act(partial(self._exchange, "renew", change), self._bring(then)))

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
        while True:
            quiet = self._longest() > QUIET_CUT and time.monotonic() >= self._no_cut_before
            act = self._writer.take(QUIET_S if quiet else None)
            if act is None and self._writer.ending:
                break
            if act is not None:
                act.then(self._piece(act) if act.event else self._do(act))
            self._cut(JOURNAL_CUT if act else QUIET_CUT)
        self._shut()

    def _piece(self, act: _Act) -> Answer:
        """One act on a file, again and again while it may still succeed."""
        event, tries = EVENTS[act.event], 0
        while True:
            if (fault := self._why_not(act.event, event)) is not None:
                return Answer(fault=fault)
            answer = self._try(act, event)
            if answer.fault is None:
                if self._told_kind in PASSING:
                    self._say(None)
                return answer
            kind = answer.fault.kind
            if kind == "broken":
                self._find_the_broken()
                if self._fault is None and not tries:   # it was derived.db, and there is a new one
                    tries = 1
                    continue
            if kind not in PASSING:
                return answer
            # A moment's hold is waited out for everybody. Longer, and for a full drive at all, only a hand's act stays.
            last = self._writer.ending or not event.hand and (kind == "full" or tries == len(AGAIN_S) - 1)
            if last or kind == "full" or tries == 4:
                self._say(answer.fault)
            if last:
                return answer
            self._writer.rest(AGAIN_S[min(tries, len(AGAIN_S) - 1)])
            tries += 1

    def _why_not(self, name: str, event: Event) -> Fault | None:
        if event.file not in self._writing or self._fault and event.file == "library":
            return self._fault or Refused("closed").fault
        if event.hand:
            return None
        if self._writer.ending:
            return Refused("closed").fault
        if name in self._brake.stopped:
            return Refused("stopped").fault
        if self._longest() > JOURNAL_MOST:
            self._cut(0)
            if self._longest() > JOURNAL_MOST:          # a question still holds it
                return Refused("held", self._folder).fault
        return None

    def _try(self, act: _Act, event: Event) -> Answer:
        connection = self._writing[event.file]
        try:
            if event.flush:
                connection.execute("PRAGMA synchronous=FULL")
            try:
                connection.execute("BEGIN IMMEDIATE")
                value = act.do(connection)
                connection.execute("COMMIT")
            finally:
                if connection.in_transaction:           # a full drive has undone it already
                    connection.execute("ROLLBACK")
                if event.flush:
                    connection.execute("PRAGMA synchronous=NORMAL")
            answer = Answer(value)
        except sqlite3.Error as error:
            answer = Answer(fault=self._fault_of(error))
        except Exception as error:                      # the piece's own fault, and no disk's: once more would not help
            logger.error("[LIBRARY] %s failed in %s", act.event, _where(error))
            answer = Answer(fault=Refused("failed").fault)
        self._charge(act.event, self._journals[event.file].written(act.event), act.songs)
        return answer

    def _charge(self, event: str, bytes_: int, songs: Collection[Hashable] = ()) -> None:
        if self._brake.charge(event, bytes_, songs):
            self._say(Refused("stopped").fault)

    def _longest(self) -> int:
        return max((journal.bytes for journal in self._journals.values()), default=0)

    def _cut(self, above: int) -> None:
        """Puts each journal that is longer into its file. A hand that waits goes first, unless it grows too long."""
        for which, journal in self._journals.items():
            if journal.bytes > above and (not self._writer.called() or self._writer.ending or journal.bytes > 2 * above):
                try:
                    for event, bytes_ in journal.cut(self._writing[which]).items():
                        self._charge(event, bytes_)
                except (sqlite3.Error, OSError) as error:               # nothing is lost: it is still in the journal
                    self._no_cut_before = time.monotonic() + CUT_AGAIN_S
                    if self._fault_of(error).kind == "broken":
                        return self._find_the_broken()

    def _open(self) -> Opened:
        if self._writing:
            if self._fault and self._fault.kind == "broken":
                raise Refused("broken")
            return self._opened
        try:
            files.check_place(self._folder, self._known)
            self._take_the_lock()
            opened = files.bring(self._folder, self._library, known=self._known, app=self._app)
            self._paths["derived"] = self._folder / files.bring_derived(self._folder, self._derived, opened.edition, self._app)
            for which in ("library", "derived") if opened.writes else ("derived",):
                self._journals[which] = Journal(self._paths[which])
                self._writing[which] = files.connect(self._paths[which])
                self._journals[which].begin()
            files.same_edition(self._writing["derived"], self._derived, opened.edition)
        except Exception as error:
            self._let_go()
            self._opened, self._fault = None, self._fault_of(error)
            raise Refused(self._fault) from error
        self._known, self._opened = True, opened
        self._fault = None if opened.writes else Refused("newer_reads").fault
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

    def _let_go(self) -> None:
        for which, connection in self._writing.items():
            self._journals[which].shut(connection)
        self._writing.clear()
        self._journals.clear()

    def _exchange(self, event: str, change: Callable[[], None]) -> Opened:
        """Reader and writer let go of the files, ``change`` puts another in the place of one, and all is opened again: the new
        one, or the old one if there was no change."""
        go, rested, refused = threading.Event(), threading.Event(), None

        def rest() -> None:
            self._stop_reading()
            rested.set()
            go.wait()

        if self._reader.give(_Act(rest)):
            rested.wait()
        else:
            self._reader.join()
        try:
            self._let_go()
            try:
                change()
            except Exception as error:
                refused = error
            self._charge(event, files.size(self._paths["library"]))
            try:
                opened = self._open()
            except Refused:
                self._say(self._fault)
                if refused is None:
                    raise
        finally:
            go.set()
        if refused is not None:
            raise refused
        return opened

    def _rewrite(self) -> list[str]:
        if self._fault or "rewrite" in self._brake.stopped or not files.rewrite_is_due(self._writing["library"]):
            return []
        self._exchange("rewrite", partial(files.rewrite, self._folder, self._library,
                                          lambda: self._writer.called() or self._reader.called()))
        return ["rewrite"]

    def _find_the_broken(self) -> None:
        """SQLite met a page that cannot be right. What can be made again is made again; about the library the listener decides."""
        derived = self._paths["derived"]
        try:
            with closing(files.connect(derived, "ro")) as connection:
                whole = files.one(connection, "PRAGMA quick_check(1)") == "ok"
        except sqlite3.Error:
            whole = False
        if whole:
            self._fault = Refused("broken").fault
            self._say(self._fault)
        else:
            self._do(_Act(partial(self._exchange, "renew", partial(
                files.derived_anew, self._folder, self._derived._replace(file=derived.name), self._opened.edition, self._app))))

    def _shut(self) -> None:
        self._reader.join()
        self._cut(0)
        self._let_go()                                  # SQLite removes the journals with the last connection
        if self._lock is not None:
            try:
                self._lock.__exit__(None, None, None)
            except OSError:                             # the drive is gone, and the lock with it
                pass
        logger.info("[LIBRARY] closed. Written since the start: %s", self._brake.summary())
        atexit.unregister(self._leave)
        if self._on_closed is not None:
            self._hand_over(self._on_closed)

    # -- The thread that reads -----------------------------------------------------------------------------------------

    def _read_all(self) -> None:
        while (act := self._reader.take()) is not None:
            self._gives_way, self._until = not act.soon, time.monotonic() + QUESTION_S
            answer = self._do(act)
            if answer.fault and answer.fault.kind == "broken" and not self._fault:
                self._writer.give(_Act(self._find_the_broken))
            act.then(answer)
        self._stop_reading()

    def _stop_reading(self) -> None:
        if self._reading is not None:
            self._reading.let_go()
            self._reading.close()
            self._reading = None

    def _the_reading(self) -> _Reading:
        if self._opened is None or self._reader.ending:
            raise Refused(self._fault or "closed")
        if self._reading is None:
            reading = files.connect(self._paths["library"], "ro", _Reading)
            reading.execute("ATTACH ? AS derived", (f"{self._paths['derived'].as_uri()}?mode=ro",))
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

    def _copy(self, why: str) -> Path:
        reading, self._until = self._the_reading(), float("inf")
        self._charge("copy", files.pages_size(reading))             # before it: one that is given up has written, too
        return files.copy(reading, self._folder, why)

    def _copy_if_due(self) -> list[str]:
        if "copy" in self._brake.stopped or not files.copy_is_due(self._the_reading(), self._folder, self._library):
            return []
        self._copy("week")
        return ["copy"]

    def _look_through(self, tables: list[str] | None) -> None:
        """One table after the other, each between two questions, and only after an end that was none."""
        def look(reading: sqlite3.Connection) -> list[str]:
            if tables is None:
                return [name for name, in reading.execute("SELECT name FROM sqlite_schema WHERE type = 'table' AND rootpage > 0")]
            if files.one(reading, 'PRAGMA quick_check("{}")'.format(tables[0].replace('"', '""'))) != "ok":
                raise Refused("broken")
            return tables[1:]

        def go_on(answer: Answer) -> None:
            if answer.value or answer.fault and answer.fault.kind == "slow":            # somebody came between: once more
                self._look_through(answer.value or tables)

        self._reader.give(_Act(partial(self._of_one_moment, look), go_on, soon=False))


def _where(error: BaseException) -> str:
    """The last place in it, and its type: its words may hold a title or a path."""
    trace, place = error.__traceback__, ""
    while trace is not None:
        place, trace = f"{Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}", trace.tb_next
    return f"{place} ({type(error).__name__})"
