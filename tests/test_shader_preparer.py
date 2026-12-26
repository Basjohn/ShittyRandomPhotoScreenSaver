"""The process that compiles what is on the lists (``core/shader_preparation/preparer.py``, ``ending.py``): what it does,
what a kill costs, how it is told to end. Real processes, with a driver that only takes time."""
from __future__ import annotations

import random
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from core.shader_preparation import ending, lists
from core.shader_preparation.lists import Store
from core.shader_preparation.preparer import Preparation
from core.shader_preparation.shader_index import ShaderIndex
from core.utils.file_locks import system_lock
from tests.shader_preparer_child import DEVICE, entries, said

ROOT = Path(__file__).resolve().parents[1]
CHILD = ROOT / "tests" / "shader_preparer_child.py"


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "prepared", "python.exe")


class _Driver:
    head = DEVICE

    def __init__(self, ms: float = 500.0, **answers) -> None:
        self.asked: list[bytes] = []
        self.ms = ms
        self.answers = answers

    def prepare(self, listed):
        name = listed.recipe.decode()
        self.asked.append(listed.recipe)
        state, why = self.answers.get(name.replace(" ", "_"), ("made", ""))
        return SimpleNamespace(state=state, ms=self.ms if state == "made" else 0.0, why=why)


def _twice(store, entries_, **answers):
    """Two starts of the preparer over them; what is ready then."""
    for _start_number in range(2):
        driver = _Driver(**answers)
        try:
            _run(driver, store, entries_)
        except RuntimeError as error:
            assert "in a row" in str(error)
    return store.ready(store.head(DEVICE))


def _run(driver, store, work, **more):
    return Preparation(driver, store, ShaderIndex({}), **more).run(work)


def test_what_is_ready_or_impossible_here_is_not_asked_for_again(store):
    driver = _Driver(recipe_1=("skipped", "this card has no mesh stages"))
    assert _run(driver, store, entries(4)) == {"made": 3, "skipped": 1, "failed": 0}
    ready = store.ready(store.head(DEVICE))
    assert len(ready.marks) == 3 and list(ready.left_out.values()) == ["skipped: this card has no mesh stages"]
    again = _Driver()
    assert _run(again, store, entries(6)) == {"made": 2, "skipped": 0, "failed": 0}
    assert again.asked == [b"recipe 4", b"recipe 5"]


@pytest.mark.parametrize("which", ("recipe_1", "recipe_3"))
def test_a_refused_recipe_is_left_out_after_the_second_run_that_refused_it(store, which):
    answers = {which: ("failed", "refused")}
    _run(_Driver(**answers), store, entries(4))
    once = store.ready(store.head(DEVICE))
    assert once.left_out == {} and len(once.marks) == 3
    _run(_Driver(**answers), store, entries(4))
    assert list(store.ready(store.head(DEVICE)).left_out.values()) == ["failed: refused"]


def test_a_driver_that_refuses_one_after_the_other_is_held_against_none_of_them(store):
    """A lost device or no memory: everything after it fails as well."""
    lost = {f"recipe_{number}": ("failed", "the device was lost") for number in range(2, 40)}
    first = _Driver(**lost)
    with pytest.raises(RuntimeError, match="in a row"):
        _run(first, store, entries(40))
    assert len(first.asked) == 2 + lists.SEVERAL
    ready = _twice(store, entries(40), **lost)
    assert len(ready.marks) == 2 and ready.left_out == {} and ready.failed == {}
    driver = _Driver()
    _run(driver, store, entries(40))
    assert len(driver.asked) == 38                                                # the next run has all of it to do


def test_what_the_driver_had_already_is_marked_with_the_lists_time(store):
    """Its own few milliseconds say nothing of a compile, and a later loss of the driver's store would go unnoticed."""
    _run(_Driver(ms=12.0), store, entries(1, ms=2500.0))
    assert [ms for ms, _when in store.ready(store.head(DEVICE)).marks.values()] == [2500.0]


def test_progress_goes_by_time(store):
    said = []
    _run(_Driver(), store, entries(1, ms=3000.0) + entries(3, ms=500.0)[1:], say=said.append)
    assert [(each.done, each.left) for each in said] == [(0, 3), (1, 2), (2, 1), (3, 0)]
    assert [each.left_ms for each in said] == [4000.0, 1000.0, 500.0, 0.0] and said[-1].done_ms == 4000.0


def test_a_driver_that_keeps_nothing_is_left_alone(store):
    def lost_twice(ready):
        ready.forgotten = 2

    store.change_ready(store.head(DEVICE), lost_twice)
    driver = _Driver()
    _run(driver, store, entries(3))
    assert driver.asked == []


# -------------------------------------------------------------------------------------------------- as a process

def _start(store, *what) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, str(CHILD), str(store.folder), *map(str, what)], stdout=subprocess.PIPE,
                            text=True, cwd=ROOT)


def _next_compile(run: subprocess.Popen) -> tuple[int, str] | None:
    """The PID and the recipe of the next compile that begins; None when it has ended."""
    return next(filter(None, map(said, run.stdout)), None)


def test_killed_at_any_moment_it_goes_on_and_repeats_at_most_the_one_in_flight(store):
    chance = random.Random(7)
    times: dict[str, int] = {}
    count = 14
    for _start_number in range(60):
        run = _start(store, "compile", 130, count)
        first = _next_compile(run)
        if first is None:
            assert run.wait(timeout=60) == 0
            break
        pid, recipe = first
        times[recipe] = times.get(recipe, 0) + 1
        time.sleep(chance.uniform(0.0, 0.6))
        psutil.Process(pid).kill()                                              # the interpreter, not its launcher
        for _pid, recipe in filter(None, map(said, run.stdout.read().splitlines())):
            times[recipe] = times.get(recipe, 0) + 1
        run.wait(timeout=60)
    else:
        pytest.fail("it never came to an end")
    ready = store.ready(store.head(DEVICE))
    # Two kills in one compile leave that one out, which is the rule; every other is ready.
    assert len(ready.marks) + len(ready.left_out) == count and set(times) == {f"recipe {n}" for n in range(count)}
    assert max(times.values()) <= lists.MOST_ENDS and len(ready.marks) > count / 2
    assert list(store.folder.glob("*.tmp")) == []


def test_a_compile_that_takes_the_process_with_it_is_left_out_after_two(store):
    codes = [_start(store, "deadly").wait(timeout=60) for _time in range(3)]
    assert codes == [5, 5, 0]
    ready = store.ready(store.head(DEVICE))
    assert len(ready.marks) == 4 and "twice" in ready.left_out[entries(2)[1].key.hex()]


def test_one_call_ends_it_in_the_middle_of_a_compile_and_is_not_held_against_it(store):
    for _time in range(3):                                          # more often than a kill would be forgiven
        run = _start(store, "compile", 60_000, 2)
        pid, recipe = _next_compile(run)
        assert recipe == "recipe 0"
        second = _start(store, "compile", 10, 2)                    # one preparer at a time for these lists
        assert second.communicate(timeout=60)[0] == "" and second.returncode == 0
        began = time.perf_counter()
        assert ending.end_preparer(store.folder) is True
        told = time.perf_counter() - began
        # Gone by now: who asked opens the driver's store next, and it is one process's at a time.
        assert not psutil.pid_exists(pid) or psutil.Process(pid).wait(timeout=0.2) is not None or run.poll() == 0
        assert run.wait(timeout=20) == 0 and told < 1.0
    assert store.suspected(store.head(DEVICE)) == set()
    assert store.ready(store.head(DEVICE)).marks == {}


def test_it_can_be_told_before_it_has_an_instance(store):
    """The app that starts takes its own next, and the driver's store is one process's at a time."""
    run = _start(store, "slow")
    assert "listens" in run.stdout.readline()
    assert ending.end_preparer(store.folder) is True and run.wait(timeout=5) == 0


def test_it_ends_though_it_cannot_write_that_down(store):
    """Another process has the lists, for longer than the app that starts would wait."""
    run = _start(store, "compile", 60_000, 1)
    pid, _recipe = _next_compile(run)
    with system_lock(store.folder / "lock"):
        began = time.perf_counter()
        assert ending.end_preparer(store.folder) is True and time.perf_counter() - began < ending.GONE_WITHIN_S
        psutil.wait_procs([psutil.Process(pid)] if psutil.pid_exists(pid) else [], timeout=0.5)
        assert not psutil.pid_exists(pid) and run.wait(timeout=5) == 0


def test_whoever_stands_there_and_does_nothing_holds_no_start_for_long(store):
    from multiprocessing.connection import Client, Listener

    listener = Listener(ending.address(store.folder), family=ending._FAMILY)
    caller = Client(ending.address(store.folder), family=ending._FAMILY)            # the one place is taken
    began = time.perf_counter()
    ending.end_preparer(store.folder)
    assert time.perf_counter() - began < 1.5 * ending.GONE_WITHIN_S
    caller.close()
    listener.close()


def test_the_call_is_answered_at_once_when_nobody_listens(store):
    began = time.perf_counter()
    assert ending.end_preparer(store.folder) is False
    assert time.perf_counter() - began < 0.5


def test_it_never_outlives_who_started_it(store, tmp_path):
    ready = tmp_path / "ready"
    subprocess.run([sys.executable, str(CHILD), str(store.folder), "parent", str(ready)], cwd=ROOT, timeout=60, check=True)
    pid = int(ready.read_text(encoding="utf-8").split()[0])
    try:
        psutil.Process(pid).wait(timeout=20)
    except psutil.NoSuchProcess:
        pass


def test_for_a_program_of_another_name_it_prepares_nothing(tmp_path):
    run = subprocess.run([sys.executable, "-m", "rendering.native.prepare_shaders", "--program", "SRPSS_Dashboard.exe"],
                         cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert run.returncode == 2 and "of no use to SRPSS_Dashboard.exe" in run.stderr and run.stdout == ""


@pytest.mark.parametrize("entry", ("main", "main_dashboard"))
def test_the_products_own_executable_is_the_preparer(entry, monkeypatch):
    import importlib

    from core.shader_preparation.preparer import FLAG
    from rendering.native import prepare_shaders

    module = importlib.import_module(entry)
    given = []
    monkeypatch.setattr(prepare_shaders, "main", lambda argv: given.append(argv) or 0)
    monkeypatch.setattr(sys, "argv", [entry, FLAG, "--program", "x.exe"])
    assert module.main() == 0 and given == [["--program", "x.exe"]]
