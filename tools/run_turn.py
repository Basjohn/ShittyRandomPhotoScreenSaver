"""One heavy run at a time to a turn: every agent's test, capture, bake or measuring run starts through this.

    python tools/run_turn.py -- python tests/run_chunked.py --chunks 8 --jobs 1 --log tests/test_x.py
    python tools/run_turn.py --ahead -- python ...      (only the run the operator waits for; the lead says which)
    python tools/run_turn.py --alone -- python ...      (what times the card or the processor: nothing runs beside it)
    python tools/run_turn.py --until "ice: tests"       (returns when the run of that --what is over; see ``until``)
    python tools/run_turn.py --show

The agents of one session run in their own worktrees and cannot see each other's work. On 23 Dec six of them left
0.3 GB of the operator's 32 GB beside a game of 16 GB: Windows then pages to C:, an SSD, and everything stutters. So:

- at most ``TURNS`` runs at once on this machine, whoever starts them, first come first served, but for a run that
  asks with ``--ahead``: it goes before all that wait without it;
- a run starts only while memory is free: ``FIRST_NEEDS_GB`` when nothing else runs, ``NEXT_NEEDS_GB`` beside another,
  only while the processor is no more than ``BUSY`` percent taken, and ``SETTLE_SECONDS`` after the last start, when
  that one has taken its share. So the machine decides how many run: four on a quiet one, one or two beside a game;
- a run with ``--alone`` waits until nothing runs and keeps the others waiting until it is done: measuring only;
- each run leaves a line in ``history.csv`` beside the turns: how long it waited and ran, and what memory was free;
- it runs below normal priority, and what it puts in ``%TEMP%`` goes to a hard disk instead of C:;
- the shaders NVIDIA's driver compiles for it go to a store of their own on that disk (28 Dec): the machine's is one for
  all programs, ends at 1 GB, and our runs filled it, which leaves the screensaver to compile anew at each start. A run
  with ``--alone`` measures what the operator has and keeps the machine's;
- its programs come last on the graphics card, but for a run with ``--alone``: Windows serves the program in front first and
  the others alike, so on 23 Dec a helper's pictures took the card from the operator's Dashboard as soon as another window
  was in front (90 frames a second fell to between 5 and 56);
- a run inside a run (a tool that starts tools through this) goes straight on.

The turns are locks on files, which the system drops with the process, so a killed run never blocks the next one.
The command's exit code is passed on; 75 means no turn came within ``--wait-minutes`` and nothing was run.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Sequence

import psutil

TURNS = 4
FIRST_NEEDS_GB = 2.0
NEXT_NEEDS_GB = 5.0
BUSY = 50.0
SETTLE_SECONDS = 20.0
NO_TURN = 75
INSIDE = "SRPSS_RUN_TURN"
SCRATCH = Path("D:/Temp/Scratch/SRPSS")
_LOCKED_BYTE = 4096                     # past the holder's note, which stays readable while the byte is locked
_AHEAD_NS = 10 ** 18                    # taken off an --ahead ticket's number: lower than any other, in order among themselves
_ALONE = "alone: "                      # how the note of a run begins that must have the machine for itself
_YOUNG_SECONDS = 5.0                    # a ticket this new may not be locked yet: it counts as waiting


def _free_gb() -> float:
    return psutil.virtual_memory().available / 1024 ** 3


class _Lock:
    """An exclusive lock on one file, never waited for here."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._file = None

    def take(self) -> bool:
        file = open(self._path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt
                file.seek(_LOCKED_BYTE)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self._file = file
        return True

    def note(self, text: str) -> None:
        self._file.truncate(0)
        self._file.write(text.encode("utf-8")[:_LOCKED_BYTE])
        self._file.flush()

    def drop(self) -> None:
        if self._file is None:
            return
        self._file.truncate(0)
        if sys.platform == "win32":
            import msvcrt
            self._file.seek(_LOCKED_BYTE)
            msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
        self._file.close()
        self._file = None


def _note_of(path: Path) -> str:
    try:
        # Unbuffered, so never past the note: the byte after it is locked while its run lives.
        with open(path, "rb", buffering=0) as file:
            return file.read(_LOCKED_BYTE).decode("utf-8", "replace") or "a run"
    except OSError:
        return "a run"


def _last_on_the_card(pid: int) -> None:
    """Give the program ``pid`` the lowest of Windows' graphics priorities (``D3DKMT_SCHEDULINGPRIORITYCLASS_IDLE``). One step
    below normal changed nothing beside a program of 4 ms a frame; this halved what that one waited (23 Dec)."""
    import ctypes
    from ctypes import wintypes

    kernel, graphics = ctypes.WinDLL("kernel32"), ctypes.WinDLL("gdi32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    graphics.D3DKMTSetProcessSchedulingPriorityClass.argtypes = [wintypes.HANDLE, ctypes.c_int]
    handle = kernel.OpenProcess(0x0200 | 0x0400, False, pid)        # PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION
    if handle:
        graphics.D3DKMTSetProcessSchedulingPriorityClass(handle, 0)
        kernel.CloseHandle(handle)


def _yield_the_card(done: threading.Event, pause: float = 0.5) -> None:
    """Until ``done``: every program this run starts comes last on the card. A child does not inherit that, so each is told."""
    told: set[tuple[int, float]] = set()
    while not done.wait(pause):
        try:
            for child in psutil.Process().children(recursive=True):
                name = (child.pid, child.create_time())
                if name not in told:
                    told.add(name)
                    _last_on_the_card(child.pid)
        except (psutil.Error, OSError):         # one that ended while it was looked at
            continue


def _busy() -> float:
    return psutil.cpu_percent(0.5)


def _remove(path: Path) -> None:
    """Take a ticket away. Windows refuses while another waiter reads it; one that stays is no longer locked, and the next
    waiter takes it away."""
    for _ in range(20):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.01)


class Turns:
    def __init__(self, folder: Path, *, free_gb: Callable[[], float] = _free_gb, busy: Callable[[], float] = _busy,
                 settle: float = SETTLE_SECONDS) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._folder = folder
        self._free_gb = free_gb
        self._busy = busy
        self._settle = settle

    def _turn(self, number: int) -> Path:
        return self._folder / f"turn_{number}.txt"

    def _held(self) -> list[Path]:
        found = []
        for number in range(TURNS):
            lock = _Lock(self._turn(number))
            if lock.take():
                lock.drop()
            else:
                found.append(self._turn(number))
        return found

    def under_way(self) -> list[str]:
        """Who runs now, by their own notes."""
        return [_note_of(path) for path in self._held()]

    def remember(self, line: str) -> None:
        path = self._folder / "history.csv"
        head = "" if path.exists() else "asked,waited s,ran s,free GB at the start,exit,what\n"
        with open(path, "a", encoding="utf-8") as file:
            file.write(head + line + "\n")

    def waiting(self) -> list[Path]:
        """The tickets of those who wait, in the order they came. A ticket whose process is gone is taken away."""
        found = []
        for path in sorted(self._folder.glob("wait_*.txt")):
            lock = _Lock(path)
            try:
                if not lock.take():
                    found.append(path)
                    continue
                lock.drop()
                if time.time() - path.stat().st_mtime < _YOUNG_SECONDS:
                    found.append(path)
                else:
                    path.unlink()
            except OSError:             # its owner took it away in between
                continue
        return found

    def try_take(self, what: str, *, alone: bool = False) -> tuple[_Lock | None, str]:
        """A turn, or why there is none now. Only the first in the queue asks, so two never judge the same memory."""
        held = self._held()
        others = [_note_of(path) for path in held]
        if len(others) >= (1 if alone else TURNS) or any(note.startswith(_ALONE) for note in others):
            return None, f"{len(others)} run(s) under way: " + "; ".join(others)
        needed = NEXT_NEEDS_GB if others else FIRST_NEEDS_GB
        if self._free_gb() < needed:
            return None, f"less than {needed:g} GB of memory free, {len(others)} run(s) under way"
        if others and time.time() - max(path.stat().st_mtime for path in held) < self._settle:
            return None, "the last run has just started"
        if others and self._busy() > BUSY:
            return None, f"the processor is more than {BUSY:g} % taken, {len(others)} run(s) under way"
        for number in range(TURNS):
            lock = _Lock(self._turn(number))
            if lock.take():
                lock.note(_ALONE * alone + what)
                return lock, ""
        return None, "a turn was just taken"

    def until(self, what: str, seconds: float, *, appear: float = 15.0, pause: float = 1.0) -> bool:
        """True once no run with ``what`` in its note waits or runs, False after ``seconds``. One just started in the
        background has ``appear`` seconds to come into the queue, unless one of that name is over already."""
        start, seen = time.monotonic(), False
        while time.monotonic() - start < seconds:
            notes = []
            for path in self.waiting():
                try:
                    notes.append(_note_of(path))
                except OSError:         # it got its turn, or gave up, in between
                    seen = True
            notes += self.under_way()   # after the queue: a run holds its turn before it leaves that, so one of the two sees it
            here = any(what in note for note in notes)
            seen = seen or here
            if not here and (seen or time.monotonic() - start >= appear or self.last(what, 60.0)):
                return True
            time.sleep(pause)
        return False

    def last(self, what: str, within: float = float("inf")) -> str:
        """The newest line of the history whose run was called ``what`` and ended no more than ``within`` seconds ago."""
        path, name = self._folder / "history.csv", " ".join(what.replace(",", ";").split())
        if not path.exists() or time.time() - path.stat().st_mtime > within:
            return ""
        found = [line for line in path.read_text(encoding="utf-8").splitlines()[1:] if name in line]
        for line in reversed(found[-1:]):
            asked, waited, ran = line.split(",")[:3]
            if time.time() - time.mktime(time.strptime(asked, "%Y-%m-%d %H:%M:%S")) - float(waited) - float(ran) <= within:
                return line
        return ""

    def wait(self, what: str, minutes: float, *, ahead: bool = False, alone: bool = False, pause: float = 2.0) -> _Lock | None:
        """The next free turn, first come first served: a numbered ticket each, the lowest one asks."""
        deadline = time.monotonic() + minutes * 60
        ticket_path = self._folder / f"wait_{time.time_ns() - _AHEAD_NS * ahead:020d}_{os.getpid()}.txt"
        ticket, queue, said = _Lock(ticket_path), _Lock(self._folder / "queue.txt"), None
        while not ticket.take():        # another waiter is just looking at it
            time.sleep(0.01)
        ticket.note(what)
        queued = False
        try:
            while True:
                before = [path for path in self.waiting() if path.name < ticket_path.name]
                if before:              # also one that came later and goes ahead
                    queue.drop()
                queued = not before and (queued or queue.take())
                turn, why = self.try_take(what, alone=alone) if queued else (None, f"{len(before)} before this one")
                if turn is not None:
                    return turn
                if why != said:
                    print(f"[RUN_TURN] waiting: {why}", flush=True)
                    said = why
                if time.monotonic() >= deadline:
                    return None
                time.sleep(pause)
        finally:
            queue.drop()
            ticket.drop()
            _remove(ticket_path)


def _environment(*, alone: bool = False) -> dict[str, str]:
    env = dict(os.environ, **{INSIDE: "1"})
    if SCRATCH.parent.parent.is_dir():
        temp = SCRATCH / "run_temp"
        temp.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = env["TMP"] = str(temp)
        if not alone:
            store = SCRATCH / "driver_store"
            store.mkdir(exist_ok=True)
            env.setdefault("__GL_SHADER_DISK_CACHE_PATH", str(store))
    return env


def run(command: Sequence[str], *, turns: Turns, what: str, minutes: float, ahead: bool = False, alone: bool = False) -> int:
    if os.environ.get(INSIDE):
        return subprocess.run(list(command)).returncode
    asked = time.time()
    turn = turns.wait(what, minutes, ahead=ahead, alone=alone)
    if turn is None:
        print(f"[RUN_TURN] no turn in {minutes:g} minutes; nothing was run", flush=True)
        return NO_TURN
    began, free, code, done = time.time(), _free_gb(), None, threading.Event()
    try:
        if sys.platform == "win32":
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)      # children inherit it
            if not alone:
                threading.Thread(target=_yield_the_card, args=(done,), daemon=True).start()
        code = subprocess.run(list(command), env=_environment(alone=alone)).returncode
        return code
    finally:
        done.set()
        turn.drop()
        name = " ".join(what.replace(",", ";").split())
        turns.remember(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(asked))},{began - asked:.0f},"
                       f"{time.time() - began:.0f},{free:.1f},{'' if code is None else code},{name}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--what", help="a few words for those who wait (default: the worktree and the command)")
    parser.add_argument("--wait-minutes", type=float, default=120.0)
    parser.add_argument("--ahead", action="store_true", help="before all who wait without it; the lead says who may")
    parser.add_argument("--alone", action="store_true", help="nothing runs beside it: only for what measures time")
    parser.add_argument("--until", metavar="WHAT", help="wait here, at most 9.5 minutes, until the run with these words in "
                        "its --what is over; exit 3 when it is not. Several calls in one message wait longer for one wake")
    parser.add_argument("--show", action="store_true", help="who runs now, who waits, and the free memory")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    turns = Turns(SCRATCH / "run_turns" if SCRATCH.parent.parent.is_dir() else Path.home() / ".cache/srpss_run_turns")
    if args.show:
        print("\n".join(turns.under_way()) or "nothing runs", f"\n{_free_gb():.1f} GB of memory free", sep="")
        for place, path in enumerate(turns.waiting(), 1):
            print(f"waits, {place}: {_note_of(path)}")
        return 0
    if args.until:
        over = turns.until(args.until, 570.0)
        print(f"[RUN_TURN] over: {turns.last(args.until) or 'no run of that name'}" if over else
              f"[RUN_TURN] still waiting or running: {args.until}", flush=True)
        return 0 if over else 3
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command after --")
    program = shutil.which(command[0])
    if program is None:                 # said now, not after an hour of waiting
        parser.error(f"no such program: {command[0]}")
    command = [os.path.abspath(program), *command[1:]]
    what = args.what or f"{Path.cwd().name}: {' '.join(command)[:120]}"
    return run(command, turns=turns, what=what, minutes=args.wait_minutes, ahead=args.ahead, alone=args.alone)


if __name__ == "__main__":
    raise SystemExit(main())
