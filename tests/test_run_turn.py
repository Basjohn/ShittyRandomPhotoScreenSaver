"""Heavy runs take turns across every agent's worktree (``tools/run_turn.py``)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tools import run_turn

ROOT = Path(__file__).resolve().parents[1]
IN_A_TURN = run_turn.INSIDE in os.environ         # before the fixture below takes it away
HOLD = """
import sys, time
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from tools.run_turn import Turns
turn = Turns(Path(sys.argv[2]), free_gb=lambda: 99.0, busy=lambda: 0.0, settle=0.0).wait("held", 0.1)
print("held" if turn else "none", flush=True)
time.sleep(60)
"""


@pytest.fixture(autouse=True)
def _outside_any_turn(monkeypatch):
    monkeypatch.delenv(run_turn.INSIDE, raising=False)


def _turns(tmp_path, free=99.0, settle=0.0, busy=0.0):
    return run_turn.Turns(tmp_path / "turns", free_gb=lambda: free, busy=lambda: busy, settle=settle)


def _hold(tmp_path):
    process = subprocess.Popen([sys.executable, "-c", HOLD, str(ROOT), str(tmp_path / "turns")],
                               stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "held"
    return process


def _end(process):
    process.kill()
    process.wait(10)
    process.stdout.close()


def test_a_run_waits_for_a_turn_and_a_killed_run_gives_its_own_back(tmp_path):
    held = [_hold(tmp_path) for _ in range(run_turn.TURNS)]
    try:
        turns = _turns(tmp_path)
        assert turns.under_way() == ["held"] * run_turn.TURNS
        assert turns.wait("mine", 0.0) is None
        _end(held.pop())
        turn = turns.wait("mine", 0.2, pause=0.05)
        assert turn is not None
        turn.drop()
    finally:
        for process in held:
            _end(process)


def test_the_first_who_waits_gets_the_next_turn(tmp_path):
    held = [_hold(tmp_path) for _ in range(run_turn.TURNS)]
    came, got = [], []

    def wait(name):
        turn = _turns(tmp_path).wait(name, 1.0, pause=0.02 if name == "late" else 0.3)     # the late one asks far oftener
        got.append(name)
        turn.drop()

    waiters = []
    try:
        for name in ("early", "middle", "late"):
            waiters.append(threading.Thread(target=wait, args=(name,), daemon=True))
            waiters[-1].start()
            came.append(name)
            until = time.monotonic() + 10
            while len(_turns(tmp_path).waiting()) < len(came) and time.monotonic() < until:
                time.sleep(0.01)
        assert [run_turn._note_of(path) for path in _turns(tmp_path).waiting()] == came
        _end(held.pop())
        for waiter in waiters:
            waiter.join(20)
        assert got == came
        assert _turns(tmp_path).waiting() == []
    finally:
        for process in held:
            _end(process)


def test_a_run_ahead_stands_before_all_who_came_earlier_and_behind_one_ahead_before_it(tmp_path):
    held = [_hold(tmp_path) for _ in range(run_turn.TURNS)]
    waiters = []
    try:
        for count, (name, ahead) in enumerate((("first", False), ("second", False), ("ahead", True), ("ahead too", True)), 1):
            waiters.append(threading.Thread(target=_turns(tmp_path).wait, args=(name, 0.05), kwargs={"ahead": ahead}, daemon=True))
            waiters[-1].start()
            until = time.monotonic() + 10
            while len(_turns(tmp_path).waiting()) < count and time.monotonic() < until:
                time.sleep(0.01)
        assert [run_turn._note_of(path) for path in _turns(tmp_path).waiting()] == ["ahead", "ahead too", "first", "second"]
    finally:
        for waiter in waiters:
            waiter.join(20)
        for process in held:
            _end(process)


def test_a_run_ahead_passes_one_that_already_stands_first(tmp_path):
    held = [_hold(tmp_path) for _ in range(run_turn.TURNS)]
    came, waiters = [], []

    def wait(name, ahead):
        turn = _turns(tmp_path).wait(name, 0.5, ahead=ahead, pause=0.02)
        came.append(name)
        if turn is not None:
            turn.drop()

    def first_in_line():
        queue = run_turn._Lock(tmp_path / "turns" / "queue.txt")
        free = queue.take()
        if free:
            queue.drop()
        return not free

    try:
        for name, ahead in (("first", False), ("ahead", True)):
            waiters.append(threading.Thread(target=wait, args=(name, ahead), daemon=True))
            waiters[-1].start()
            until = time.monotonic() + 10
            while not (first_in_line() and len(_turns(tmp_path).waiting()) == len(waiters)) and time.monotonic() < until:
                time.sleep(0.05)
        time.sleep(0.3)                 # more than a look of each
        _end(held.pop())
        for waiter in waiters:
            waiter.join(20)
        assert came == ["ahead", "first"]
    finally:
        for process in held:
            _end(process)


def test_the_ticket_of_a_killed_run_holds_nobody_back(tmp_path, monkeypatch):
    turns = _turns(tmp_path)
    left = tmp_path / "turns" / "wait_00000000000000000001_1.txt"
    left.write_text("killed")
    assert turns.wait("mine", 0.0) is None                     # new enough to be one that is just being locked
    monkeypatch.setattr(run_turn, "_YOUNG_SECONDS", 0.0)
    turn = turns.wait("mine", 0.0)
    assert turn is not None and not left.exists()
    turn.drop()


def test_little_free_memory_holds_a_run_back_and_a_second_run_needs_more(tmp_path):
    assert _turns(tmp_path, run_turn.FIRST_NEEDS_GB - 0.1).wait("mine", 0.0) is None
    first = _turns(tmp_path, run_turn.FIRST_NEEDS_GB + 0.1).wait("mine", 0.0)
    assert first is not None
    assert _turns(tmp_path, run_turn.FIRST_NEEDS_GB + 0.1).wait("other", 0.0) is None
    second = _turns(tmp_path, run_turn.NEXT_NEEDS_GB + 0.1).wait("other", 0.0)
    assert second is not None
    first.drop()
    second.drop()


def test_a_run_starts_when_the_one_before_it_has_taken_its_memory(tmp_path):
    first = _turns(tmp_path, settle=60.0).wait("first", 0.0)
    assert first is not None                                    # nothing runs, so nothing has to settle
    turn, why = _turns(tmp_path, settle=60.0).try_take("next")
    assert turn is None and "just started" in why
    turn, _ = _turns(tmp_path, settle=0.0).try_take("next")
    assert turn is not None
    first.drop()
    turn.drop()


def test_a_busy_processor_holds_a_second_run_back_and_never_the_first(tmp_path):
    first = _turns(tmp_path, busy=run_turn.BUSY + 1).wait("first", 0.0)
    assert first is not None
    assert _turns(tmp_path, busy=run_turn.BUSY + 1).try_take("next")[0] is None
    turn, _ = _turns(tmp_path, busy=run_turn.BUSY - 1).try_take("next")
    assert turn is not None
    first.drop()
    turn.drop()


def test_a_run_alone_has_nobody_beside_it(tmp_path):
    other = _turns(tmp_path).wait("other", 0.0)
    assert _turns(tmp_path).try_take("measuring", alone=True)[0] is None
    other.drop()
    alone, _ = _turns(tmp_path).try_take("measuring", alone=True)
    assert alone is not None and _turns(tmp_path).try_take("other")[0] is None
    alone.drop()
    other, _ = _turns(tmp_path).try_take("other")
    assert other is not None
    other.drop()


def test_a_ticket_that_somebody_reads_does_not_end_the_run(tmp_path):
    ticket = tmp_path / "wait_1.txt"
    with open(ticket, "a+b"):
        run_turn._remove(ticket)                                # Windows refuses; the run goes on
    run_turn._remove(ticket)
    assert not ticket.exists()


def test_the_command_runs_once_with_its_exit_code_and_its_temp_off_the_system_drive(tmp_path, monkeypatch):
    monkeypatch.setattr(run_turn, "SCRATCH", tmp_path / "disk" / "Scratch" / "SRPSS")
    (tmp_path / "disk").mkdir()
    note = tmp_path / "note.txt"
    code = f"import os,sys; open({str(note)!r},'a').write(os.environ['TEMP']+'\\n'); sys.exit(7)"
    assert run_turn.run([sys.executable, "-c", code], turns=_turns(tmp_path), what="mine", minutes=0.1) == 7
    assert note.read_text().splitlines() == [str(tmp_path / "disk" / "Scratch" / "SRPSS" / "run_temp")]
    assert _turns(tmp_path).under_way() == []
    head, line = (tmp_path / "turns" / "history.csv").read_text(encoding="utf-8").splitlines()
    assert len(head.split(",")) == len(line.split(",")) and line.endswith(",7,mine")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own graphics priorities")
@pytest.mark.parametrize("alone, expected", [(False, 0), (True, 2)], ids=["beside others", "timing alone"])
def test_a_helpers_programs_come_last_on_the_graphics_card(tmp_path, alone, expected):
    """0 is the lowest class and 2 the ordinary one, which a run that times the card keeps."""
    if alone and IN_A_TURN:
        pytest.skip("this test runs inside another's turn, whose watcher sets every program below it last")
    note = tmp_path / "note.txt"
    code = f"""
import ctypes, time
from ctypes import wintypes
graphics, kernel = ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
kernel.GetCurrentProcess.restype = wintypes.HANDLE
graphics.D3DKMTGetProcessSchedulingPriorityClass.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_int)]
held, until = ctypes.c_int(-1), time.monotonic() + 3.0
while held.value != 0 and time.monotonic() < until:
    time.sleep(0.05)
    graphics.D3DKMTGetProcessSchedulingPriorityClass(kernel.GetCurrentProcess(), ctypes.byref(held))
open({str(note)!r}, "w").write(str(held.value))
"""
    assert run_turn.run([sys.executable, "-c", code], turns=_turns(tmp_path), what="mine", minutes=0.1, alone=alone) == 0
    assert note.read_text() == str(expected)


def test_without_a_turn_nothing_runs(tmp_path):
    note = tmp_path / "note.txt"
    code = f"open({str(note)!r},'w')"
    assert run_turn.run([sys.executable, "-c", code], turns=_turns(tmp_path, 0.0), what="mine",
                        minutes=0.0) == run_turn.NO_TURN
    assert not note.exists()


def test_a_run_inside_a_run_takes_no_second_turn(tmp_path, monkeypatch):
    monkeypatch.setitem(os.environ, run_turn.INSIDE, "1")
    started = time.monotonic()
    assert run_turn.run([sys.executable, "-c", "raise SystemExit(3)"], turns=_turns(tmp_path, 0.0), what="mine",
                        minutes=5.0) == 3
    assert time.monotonic() - started < 60


def test_a_program_is_looked_for_before_the_wait_and_a_relative_path_works(tmp_path, monkeypatch, capsys):
    """24 Dec: a relative path to Python waited three quarters of an hour for its turn and then could not be started."""
    started = []
    monkeypatch.setattr(run_turn, "run", lambda command, **_options: started.append(command) or 0)
    with pytest.raises(SystemExit) as stopped:
        run_turn.main(["--", "no/such/python.exe", "x.py"])
    assert stopped.value.code and not started and "no/such/python.exe" in capsys.readouterr().err
    program = Path(sys.executable)
    monkeypatch.chdir(program.parent.parent)
    assert run_turn.main(["--", f"{program.parent.name}/{program.name}", "x.py"]) == 0
    assert Path(started[0][0]) == Path(os.path.abspath(program)) and started[0][1:] == ["x.py"]


def test_a_run_keeps_its_shaders_out_of_the_machines_store_unless_it_measures(tmp_path, monkeypatch):
    monkeypatch.setattr(run_turn, "SCRATCH", tmp_path / "SRPSS")
    monkeypatch.delenv("__GL_SHADER_DISK_CACHE_PATH", raising=False)
    (tmp_path / "SRPSS").mkdir()
    own = run_turn._environment()["__GL_SHADER_DISK_CACHE_PATH"]
    assert Path(own).is_dir() and Path(own).is_relative_to(tmp_path)
    assert "__GL_SHADER_DISK_CACHE_PATH" not in run_turn._environment(alone=True)
    monkeypatch.setenv("__GL_SHADER_DISK_CACHE_PATH", "of the caller")
    assert run_turn._environment()["__GL_SHADER_DISK_CACHE_PATH"] == "of the caller"


def test_until_ends_with_the_run_it_names_and_not_before(tmp_path):
    turns = run_turn.Turns(tmp_path, free_gb=lambda: 99.0, busy=lambda: 0.0, settle=0.0)
    late = threading.Timer(0.3, lambda: holder.append(turns.wait("ice: tests", 0.1)))
    holder: list = []
    late.start()                                    # started in the background: not in the queue yet when --until begins
    threading.Timer(1.2, lambda: holder[0].drop()).start()
    began = time.monotonic()
    assert turns.until("ice: tests", 10.0, appear=5.0, pause=0.05)
    assert 1.0 < time.monotonic() - began < 4.0


def test_until_sees_a_run_that_gets_its_turn_while_it_looks(tmp_path, monkeypatch):
    """26 Dec: looked for among the runs first and in the queue after that, it was in neither, and "over" was said."""
    turns = run_turn.Turns(tmp_path, free_gb=lambda: 99.0, busy=lambda: 0.0, settle=0.0)
    where, looks = ["queue"], []

    def look(place, found):
        looks.append(place)
        here = found if where[0] == place else []
        if len(looks) == 1:
            where[0] = "turn"                       # between the first look and the second
        return here
    ticket = tmp_path / "ticket"
    ticket.write_text("ice: tests", encoding="utf-8")
    monkeypatch.setattr(turns, "waiting", lambda: look("queue", [ticket]))
    monkeypatch.setattr(turns, "under_way", lambda: look("turn", ["ice: tests"]))
    monkeypatch.setattr(turns, "last", lambda *_args: "one of that name before it")
    assert not turns.until("ice: tests", 0.2, pause=0.05)


def test_until_says_when_the_time_is_up_and_knows_a_run_that_is_over(tmp_path):
    turns = run_turn.Turns(tmp_path, free_gb=lambda: 99.0, busy=lambda: 0.0, settle=0.0)
    held = turns.wait("core: build", 0.1)
    assert not turns.until("core: build", 0.4, pause=0.05)
    held.drop()
    turns.remember(f"{time.strftime('%Y-%m-%d %H:%M:%S')},0,0,9.0,1,core: build")
    began = time.monotonic()
    assert turns.until("core: build", 10.0, appear=8.0, pause=0.05) and time.monotonic() - began < 2.0
    assert turns.last("core: build").split(",")[4] == "1"


def test_a_note_is_read_while_its_run_holds_the_lock(tmp_path):
    """``--until`` and ``--show`` read it beside the run: one fell over the locked byte behind the note (28 Dec)."""
    from tools import run_turn

    path = tmp_path / "slot"
    lock = run_turn._Lock(path)
    assert lock.take()
    try:
        lock.note("lead: window buttons")
        assert run_turn._note_of(path) == "lead: window buttons"
        lock.note("x" * (2 * run_turn._LOCKED_BYTE))
        assert set(run_turn._note_of(path)) == {"x"}
    finally:
        lock.drop()
    assert run_turn._note_of(tmp_path / "gone") == "a run"
