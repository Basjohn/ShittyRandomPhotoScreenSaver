"""One heavy run at a time to a turn: every agent's test, capture, bake or measuring run starts through this.

    python tools/run_turn.py -- python tests/run_chunked.py --chunks 8 --jobs 1 --log tests/test_x.py
    python tools/run_turn.py --ahead -- python ...      (only the run the operator waits for; the lead says which)
    python tools/run_turn.py --show

The agents of one session run in their own worktrees and cannot see each other's work. On 23 Dec six of them left
0.3 GB of the operator's 32 GB beside a game of 16 GB: Windows then pages to C:, an SSD, and everything stutters. So:

- at most ``TURNS`` runs at once on this machine, whoever starts them, first come first served, but for a run that
  asks with ``--ahead``: it goes before all that wait without it;
- a run starts only while memory is free: ``FIRST_NEEDS_GB`` when nothing else runs, ``NEXT_NEEDS_GB`` beside another;
- it runs below normal priority, and what it puts in ``%TEMP%`` goes to a hard disk instead of C:;
- a run inside a run (a tool that starts tools through this) goes straight on.

The turns are locks on files, which the system drops with the process, so a killed run never blocks the next one.
The command's exit code is passed on; 75 means no turn came within ``--wait-minutes`` and nothing was run.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Sequence

import psutil

TURNS = 2
FIRST_NEEDS_GB = 2.0
NEXT_NEEDS_GB = 5.0
NO_TURN = 75
INSIDE = "SRPSS_RUN_TURN"
SCRATCH = Path("D:/Temp/Scratch/SRPSS")
_LOCKED_BYTE = 4096                     # past the holder's note, which stays readable while the byte is locked
_AHEAD_NS = 10 ** 18                    # taken off an --ahead ticket's number: lower than any other, in order among themselves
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
    return path.read_bytes()[:_LOCKED_BYTE].decode("utf-8", "replace") or "a run"


class Turns:
    def __init__(self, folder: Path, *, free_gb: Callable[[], float] = _free_gb) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._folder = folder
        self._free_gb = free_gb

    def _turn(self, number: int) -> Path:
        return self._folder / f"turn_{number}.txt"

    def under_way(self) -> list[str]:
        """Who runs now, by their own notes."""
        found = []
        for number in range(TURNS):
            lock = _Lock(self._turn(number))
            if lock.take():
                lock.drop()
            else:
                found.append(_note_of(self._turn(number)))
        return found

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

    def try_take(self, what: str) -> tuple[_Lock | None, str]:
        """A turn, or why there is none now. Only the first in the queue asks, so two never judge the same memory."""
        others = self.under_way()
        if len(others) >= TURNS:
            return None, f"{len(others)} runs under way: " + "; ".join(others)
        needed = NEXT_NEEDS_GB if others else FIRST_NEEDS_GB
        if self._free_gb() < needed:
            return None, f"less than {needed:g} GB of memory free, {len(others)} run(s) under way"
        for number in range(TURNS):
            lock = _Lock(self._turn(number))
            if lock.take():
                lock.note(what)
                return lock, ""
        return None, "a turn was just taken"

    def wait(self, what: str, minutes: float, *, ahead: bool = False, pause: float = 2.0) -> _Lock | None:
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
                before = [] if queued else [path for path in self.waiting() if path.name < ticket_path.name]
                queued = queued or (not before and queue.take())
                turn, why = self.try_take(what) if queued else (None, f"{len(before)} before this one")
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
            ticket_path.unlink(missing_ok=True)


def _environment() -> dict[str, str]:
    env = dict(os.environ, **{INSIDE: "1"})
    if SCRATCH.parent.parent.is_dir():
        temp = SCRATCH / "run_temp"
        temp.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = env["TMP"] = str(temp)
    return env


def run(command: Sequence[str], *, turns: Turns, what: str, minutes: float, ahead: bool = False) -> int:
    if os.environ.get(INSIDE):
        return subprocess.run(list(command)).returncode
    turn = turns.wait(what, minutes, ahead=ahead)
    if turn is None:
        print(f"[RUN_TURN] no turn in {minutes:g} minutes; nothing was run", flush=True)
        return NO_TURN
    try:
        if sys.platform == "win32":
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)      # children inherit it
        return subprocess.run(list(command), env=_environment()).returncode
    finally:
        turn.drop()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--what", help="a few words for those who wait (default: the worktree and the command)")
    parser.add_argument("--wait-minutes", type=float, default=120.0)
    parser.add_argument("--ahead", action="store_true", help="before all who wait without it; the lead says who may")
    parser.add_argument("--show", action="store_true", help="who runs now, who waits, and the free memory")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    turns = Turns(SCRATCH / "run_turns" if SCRATCH.parent.parent.is_dir() else Path.home() / ".cache/srpss_run_turns")
    if args.show:
        print("\n".join(turns.under_way()) or "nothing runs", f"\n{_free_gb():.1f} GB of memory free", sep="")
        for place, path in enumerate(turns.waiting(), 1):
            print(f"waits, {place}: {_note_of(path)}")
        return 0
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command after --")
    what = args.what or f"{Path.cwd().name}: {' '.join(command)[:120]}"
    return run(command, turns=turns, what=what, minutes=args.wait_minutes, ahead=args.ahead)


if __name__ == "__main__":
    raise SystemExit(main())
