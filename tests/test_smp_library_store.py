"""The library's store (``smp/library/store.py``, ``files.py``, ``writes.py``): nothing a listener did is lost when it is killed, full,
held, newer, broken or on a network drive; its own work cannot run away with writes; and nobody waits for a disk.

Every proof has its control: the careless way next to it, which the same judge finds at fault. All files lie on the hard disk in
folders that go (``_library_on_d.py``), and what this whole file wrote, children included, is counted at its end.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import random
import re
import shutil
import sqlite3
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from smp.library import files, store as store_module, writes
from smp.library.files import Step
from smp.library.store import Store
from smp.library.writes import EVENTS, FREE, KB, MB, Brake, Event, Journal
from tests import _library_on_d as on_d
from tests._library_on_d import (BATCH, DERIVED, LIBRARY, NEXT, SECOND, Asked, add, batches, look, opened, run_folder, start, system_says)

#: The most this whole file may write, in all its processes.
MOST = 200 * MB


@pytest.fixture(scope="module", autouse=True)
def what_this_file_writes():
    before = system_says()
    yield
    count, theirs = on_d.children_wrote()
    wrote = system_says() - before + theirs
    print(f"\nthis file wrote {wrote / MB:.0f} MB, {theirs / MB:.0f} of them in {count} processes of its own")
    assert wrote < MOST


@pytest.fixture(autouse=True)
def what_this_test_writes(request):
    before = system_says() + on_d.children_wrote()[1]
    yield
    if (wrote := system_says() + on_d.children_wrote()[1] - before) > 3 * MB:
        print(f"[{wrote / MB:.0f} MB] {request.node.name}")


@pytest.fixture
def root():
    with run_folder() as folder:
        yield folder


def _over(process) -> str:
    """Waits for a child's end."""
    return process.communicate(timeout=120)[0]


def _state(folder: Path) -> dict[str, bytes]:
    return {file.name: file.read_bytes() for file in folder.glob("library.db*")}


def _filled(folder: Path, count: int = 3) -> Path:
    """A library with some work of the listener's in it, shut."""
    with opened(folder) as store:
        for batch in range(count):
            assert store("write", "heart", add(batch)).fault is None
        assert store("write", "list", lambda library: library.execute("INSERT INTO list (name) VALUES ('mine')")).fault is None
    return folder


# -- The ordinary way ----------------------------------------------------------------------------------------------------

def test_what_is_written_is_there_the_next_time_and_only_one_connection_can_write(root):
    with opened(root) as store:
        first = store.opened
        assert store("write", "heart", add(1)).value == [1, 2, 3, 4, 5]
        seen = store("ask", lambda library: batches(library)).value
        assert seen == {1}
        assert store("ask", add(2)).fault is not None
        assert store("write", "heart", lambda library: library.execute("INSERT INTO own (song) VALUES (999)")).fault.kind == "failed"
        # Behind what a hand did in numbers comes a flush of its own (2: FULL), behind a heart none.
        asked = [store("write", name, lambda library: files.one(library, "PRAGMA synchronous")).value for name in ("list", "heart")]
        assert asked == [2, 1]
        store("write", "cover", lambda derived: derived.execute("INSERT INTO album_sound VALUES (1, -14.0)"))
        assert store.get("SELECT loudness FROM derived.album_sound") == [(-14.0,)]
    assert sorted(os.listdir(root)) == ["derived.db", "library.db", "library.lock"]
    with opened(root) as store:
        assert store.opened.edition == first.edition and store.opened.whole and store("ask", batches).value == {1}


def test_nobody_who_asks_waits_for_the_disk(root):
    """The call comes back while the writer stands in a long act. Control: the one way that waits is refused to a hand's act."""
    with opened(root) as store:
        store.store.write("scan", lambda library: time.sleep(0.5))
        slowest = 0.0
        for n in range(200):
            began = time.perf_counter()
            store.store.write("heart", add(n), songs=(n,))
            store.store.ask(batches, lambda answer: None)
            slowest = max(slowest, time.perf_counter() - began)
        assert slowest < 0.1
        with pytest.raises(ValueError, match="nobody waits"):
            store.bring("heart", add(1))
        answers = []                                     # nor does a thread of the store's wait for itself
        store("ask", lambda library: answers.append(pytest.raises(ValueError, store.bring, "scan", add(1))))
        assert len(answers) == 1
        assert len(store("ask", batches).value) <= 200


def test_a_run_from_source_opens_nothing_in_the_users_folders(monkeypatch):
    """Control: in the built player the same place is right."""
    from core.settings.storage_paths import resolve_app_data_dir

    places = [resolve_app_data_dir() / "library", Path.home() / "AppData/Roaming/SRPSS/library", Path.home() / ".config/SRPSS/library",
              on_d.ROOT / "library"]
    for place in places:
        was = place.exists()
        with pytest.raises(RuntimeError, match="from source"):
            Asked(place)
        assert place.exists() == was
    monkeypatch.setattr(files, "is_compiled_runtime", lambda: True)
    for place in places:
        files.refuse_a_real_place(place)


# -- Killed --------------------------------------------------------------------------------------------------------------

def _kill_at_random(root: Path, turns: range, what: str = "write") -> tuple[int, list[str]]:
    """One library, killed again and again while it writes. What was told as written must be there, and no batch in half."""
    faults, folder, last = [], root / what, -1
    for turn in turns:
        process, chance, told = start(what, folder), random.Random(turn), -1
        for _ in range(chance.randint(1, 40)):          # by what it says and not by a clock: a quick disk would be filled
            told = int(process.stdout.readline())
        time.sleep(chance.uniform(0, 0.006))
        process.kill()
        told = max([told, *map(int, _over(process).split())])
        with opened(folder) as store:
            try:
                there = store("ask", batches)
                assert there.fault is None, "half a batch"
                assert set(range(told + 1)) <= there.value, "told as written and gone"
            except AssertionError as wrong:
                faults.append(str(wrong))
            # The next turn begins with an empty library and an old journal.
            assert store("write", "clear", lambda library: library.execute("DELETE FROM song")).fault is None
        last = max(last, told)
    return last, faults


def _kill_at_lines(root: Path, what: str) -> tuple[int, list[str]]:
    """Killed once before every line of ``files.py`` that this act runs, each time on a library of its own."""
    _filled(root / "seed")
    with opened(root / "seed") as store:
        assert store("copy_now").fault is None
        assert store("write", "heart", add(7)).fault is None
    act = what.partition("-")[0]

    def trial(line: int) -> tuple[str, int]:
        folder = root / f"{what}-{line}"
        shutil.copytree(root / "seed", folder)
        process = start(what, folder, line)
        said = process.stdout.readline()
        if line < 10**6:
            assert said.startswith("here"), said
            process.kill()
        said += _over(process)
        fault = ""
        try:
            _judge(folder, act)
        except (AssertionError, sqlite3.Error, files.Refused) as wrong:
            fault = f"{said.strip()}: {wrong}"
        shutil.rmtree(folder, ignore_errors=True)
        return fault or said, bool(fault)

    lines = [int(number) for number in trial(10**9)[0].split("ran")[1].split()[:400]]
    with ThreadPoolExecutor(4) as side_by_side:
        found = list(side_by_side.map(trial, lines))
    return len(lines), [said for said, wrong in found if wrong]


def _judge(folder: Path, act: str) -> None:
    """Before anybody mends anything: the library is the old one or the new one, whole. Every copy that has a name is whole. Then
    the next start: it opens, all of the listener's is there, and no half file is left."""
    form, = look(folder / "library.db", "PRAGMA user_version")[0] if not files.size(folder / "library.db-wal") else (0,)
    for copy in files.copies(folder):
        assert look(copy.path, "PRAGMA quick_check(1)") == [("ok",)], "a copy is not whole"
        assert look(copy.path, "SELECT count(*) FROM list") == [(1,)]
    if form:
        columns = {name for _, name, *_ in look(folder / "library.db", "PRAGMA table_info(own)")}
        assert ("rating" in columns) == (form == 2), "between two forms"
    with opened(folder, NEXT if act == "form" else LIBRARY) as store:
        there = store("ask", batches)
        assert there.fault is None and (there.value == {0, 1, 2, 7} or act == "back" and there.value == {0, 1, 2}), there
        assert store.get("SELECT name FROM list") == [("mine",)]
        assert store.get("PRAGMA quick_check") == [("ok",)]
    left = [file.name for file in folder.rglob("*") if re.search(r"next|part|-wal|-shm|-journal", file.name)]
    assert not left, f"left behind: {left}"
    assert all(file.stat().st_nlink == 1 for file in folder.rglob("*.db")), "a copy is the library itself"


def test_killed_in_the_middle_of_its_writes_it_keeps_all_that_was_told_as_written(root):
    """Forty times at a random moment. Control: a piece that commits twice is found in half."""
    with ThreadPoolExecutor(2) as side_by_side:
        found = list(side_by_side.map(lambda part: _kill_at_random(root / str(part[0]), part), (range(20), range(20, 40))))
    assert [faults for _, faults in found] == [[], []] and min(told for told, _ in found) > 5
    assert _kill_at_random(root, range(8), "write-careless")[1]


@pytest.mark.parametrize("what", ("form", "copy", "back"))
def test_killed_before_any_line_of_a_big_act_the_old_one_or_the_new_one_is_there(root, what):
    killed, faults = _kill_at_lines(root, what)
    print(f"\n{what}: killed {killed} times")
    assert killed > 30 and faults == []


@pytest.mark.parametrize("what", ("form-careless", "copy-careless"))
def test_control_the_careless_way_is_caught_by_the_same_judge(root, what, monkeypatch):
    """A form changed in the file itself, a copy that has its name before it is whole."""
    monkeypatch.setattr(files, "_sweep", lambda path: None)
    assert _kill_at_lines(root, what)[1]


def test_a_journal_that_ends_anywhere_gives_a_whole_library_of_an_earlier_moment(root):
    """What a cut in the power can leave: the journal as far as it reached the disk, or with rubbish in it. Control: the same done
    to the library's file itself is found, and refused as broken."""
    with opened(root / "a") as store:
        for batch in range(12):
            store("write", "heart", add(batch))
        shutil.copytree(root / "a", root / "b", ignore=shutil.ignore_patterns("*-shm", "*.lock"))
    journal, there, chance = (root / "b/library.db-wal").read_bytes(), set(), random.Random(3)
    for turn in range(24):
        end = chance.randrange(len(journal)) if turn else len(journal)
        rest = chance.randbytes(min(4000, len(journal) - end)) if turn % 2 else b""
        shutil.copytree(root / "b", root / f"c{turn}")
        (root / f"c{turn}/library.db-wal").write_bytes(journal[:end] + rest)
        with opened(root / f"c{turn}") as store:
            found = store("ask", batches)
            assert found.fault is None and found.value == set(range(len(found.value))), found
            there.add(len(found.value))
    assert max(there) == 12 and len(there) > 4
    whole = (root / "a/library.db").read_bytes()
    (root / "a/library.db").write_bytes(whole[:len(whole) // 2])
    store = Asked(root / "a")
    assert store("open").fault.kind == "broken"
    store.close()


def test_python_may_leave_with_a_full_row_and_what_a_hand_did_is_kept(root):
    """Nobody closed the store. Control: a process that ends without Python's own end loses what stood in the row."""
    process = start("leave", root / "a")
    _over(process)
    assert process.returncode == 0
    with opened(root / "a") as store:
        assert store.opened.whole and store("ask", batches).value == set(range(60))
    _over(start("leave-careless", root / "b"))
    with opened(root / "b") as store:
        assert len(store("ask", batches).value) < 60


# -- Each refusal is an answer ------------------------------------------------------------------------------------------

def _hold(path: Path, share: int = 0):
    """As a virus scanner that lets nobody in."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(ctypes.c_wchar_p(str(path)), 0x80000000, share, None, 3, 0, None)
    assert handle != ctypes.c_void_p(-1).value, ctypes.get_last_error()
    return lambda: kernel.CloseHandle(ctypes.c_void_p(handle))


def _later(folder: Path, writes_from: int, reads_from: int) -> None:
    """The library as a program of a later time leaves it: three forms on, with a table that we do not know."""
    with closing(files.connect(folder / "library.db")) as library:
        library.executescript("CREATE TABLE later (x INTEGER) STRICT; PRAGMA user_version=4")
        library.execute("UPDATE library SET writes_from = ?, reads_from = ?", (writes_from, reads_from))


def _refused(folder: Path, **more) -> files.Fault:
    store = Asked(folder, **more)
    try:
        fault = store("open").fault
        assert fault is not None
        assert fault.sentence == files.SENTENCES[fault.kind].format(place=folder, need=0) or fault.kind == "room"
        # Nothing can be asked of it, and every answer says the same reason.
        assert store("ask", batches).fault == store("write", "heart", add(1)).fault == fault
        return fault
    finally:
        store.close()


def _spoil(folder: Path, how: str) -> None:
    file = folder / "library.db"
    data = file.read_bytes()
    file.write_bytes({"rubbish": os.urandom(len(data)), "empty": b"", "cut off": data[:len(data) - 4096],
                      "another program's": data[:68] + b"\0\0\0\7" + data[72:], "no tables": data[:100] + b"\0" * (len(data) - 100)}[how])


@pytest.mark.parametrize("how", ("rubbish", "empty", "cut off", "another program's", "no tables"))
def test_a_broken_library_is_never_written_over_and_a_copy_or_an_empty_one_takes_its_place(root, how):
    _filled(root)
    with opened(root) as store:
        store("copy_now")
        store("write", "heart", add(9))
    _spoil(root, how)
    broken = _state(root)
    assert _refused(root).kind == "broken" and _state(root) == broken
    store = Asked(root)
    assert store("open").fault.kind == "broken"
    (copy, held), = store("copies").value[0]
    assert held == {"own": 3 * BATCH, "list": 1} and copy.day.split()[-1] == str(time.localtime().tm_year)
    assert store("give_back", copy).fault is None and store("ask", batches).value == {0, 1, 2}
    aside, = (root / "copies").glob("library.*.aside.*.db")
    assert aside.read_bytes() == broken["library.db"]                       # kept, to the last byte
    assert store("give_back", None).fault is None and store("ask", batches).value == set()
    store.close()


def test_the_journal_of_a_broken_library_is_kept_with_it_and_never_played_into_the_next_one(root):
    """Killed, and then its file goes bad: what stood in the journal belongs to that file."""
    _filled(root / "a")
    with opened(root / "a") as store:
        store("copy_now")
        store("write", "heart", add(9, 300))
        shutil.copytree(root / "a", root / "b", ignore=shutil.ignore_patterns("*-shm", "*.lock"))
    (root / "b/library.db").write_bytes(os.urandom(40_000))
    journal = (root / "b/library.db-wal").read_bytes()
    store = Asked(root / "b")
    assert journal and store("open").fault.kind == "broken"
    assert store("give_back", files.copies(root / "b")[0]).fault is None and store("ask", batches).value == {0, 1, 2}
    store.close()
    kept, = (root / "b/copies").glob("library.*.aside.*.db-wal")
    assert kept.read_bytes() == journal and not (root / "b/library.db-wal").exists()


def test_a_library_that_is_gone_is_no_first_start(root):
    """Control: an empty folder that never held one is."""
    _filled(root)
    with opened(root) as store:
        store("copy_now")
    (root / "library.db").unlink()
    assert _refused(root).kind == "missing" and not (root / "library.db").exists()
    shutil.rmtree(root / "copies")
    assert _refused(root, known=True).kind == "missing"
    with opened(root):
        pass


def test_a_newer_programs_library(root):
    """It is used as far as it says so itself, and never changed by a look."""
    _filled(root)
    _later(root, writes_from=4, reads_from=4)
    before = _state(root)
    assert _refused(root).kind == "newer" and _state(root) == before
    _later_numbers = "UPDATE library SET writes_from = ?, reads_from = 1"
    with closing(files.connect(root / "library.db")) as library:
        library.execute(_later_numbers, (4,))
    before = _state(root)
    with opened(root) as store:
        assert not store.opened.writes and store.heard == ["newer_reads"] and store("ask", batches).value == {0, 1, 2}
        assert store("write", "heart", add(5)).fault.kind == "newer_reads"
    assert _state(root)["library.db"] == before["library.db"]
    with closing(files.connect(root / "library.db")) as library:             # control: a table more keeps nobody out
        library.execute(_later_numbers, (1,))
    with opened(root) as store:
        assert store.opened.form == 4 and store("write", "heart", add(5)).fault is None


def test_the_second_process_is_refused_and_the_first_goes_on(root):
    process = start("hold", root)
    assert process.stdout.readline().strip() == "has it"
    assert _refused(root).kind == "open"
    process.kill()
    _over(process)
    with opened(root) as store:                          # the system let go of it with the process
        assert _refused(root).kind == "open"             # nor two in one process
        assert store("write", "heart", add(1)).fault is None


@pytest.mark.skipif(os.name != "nt", reason="only Windows lets one program lock another out")
def test_a_scanner_is_waited_for_and_then_called_by_its_name(root, monkeypatch):
    _filled(root)
    let_go = _hold(root / "library.db")
    threading.Timer(1.0, let_go).start()
    with opened(root) as store:
        assert store("ask", batches).value == {0, 1, 2}
    monkeypatch.setattr(files, "PATIENCE_S", 0.2)
    monkeypatch.setattr(files._patiently, "__defaults__", (0.2,))
    before, let_go = _state(root), _hold(root / "library.db", share=1)
    fault = _refused(root)
    let_go()
    assert fault.kind == "held" and "damaged" not in fault.sentence and _state(root) == before


def test_a_form_or_a_copy_waits_for_a_scanner_too(root):
    """Somebody reads the library and lets nobody replace it, for a second."""
    _filled(root)
    with open(root / "library.db", "rb") as reader:     # Python lets others read and write, but not replace
        threading.Timer(1.0, reader.close).start()
        with opened(root, NEXT) as store:
            assert store.opened.form == 2 and store("ask", batches).value == {0, 1, 2}


def test_a_network_drive_is_refused(root):
    """By the name of the share, where this PC lets us see its own drive so, and by what Linux says of its mounts."""
    mounts = ("21 1 8:1 / / rw - ext4 /dev/sda1 rw\n36 21 0:31 / /home/me/My\\040Music rw,nosuid shared:1 - cifs //nas/music rw\n"
              "40 21 0:40 / /home/me/My\\040Music/here rw - btrfs /dev/sdb1 rw\n41 21 0:41 / /mnt/d rw - 9p D: rw\n")
    assert [files._file_system(path, mounts) for path in
            ("/home/me/library", "/home/me/My Music/library", "/home/me/My Musical", "/home/me/My Music/here/x", "/mnt/d/library")] == [
        "ext4", "cifs", "ext4", "btrfs", "9p"]
    files.check_place(root, False)                       # control: this one is a drive of this computer
    share = Path(f"//localhost/{root.drive[0]}$", *root.parts[1:]) if os.name == "nt" else root
    if os.name != "nt" or not share.is_dir():
        pytest.skip("this PC shows its drives under no network name")
    with pytest.raises(files.Refused) as refused:
        files.check_place(share / "library", False)
    assert refused.value.fault.kind == "network" and not (root / "library").exists()


def test_a_drive_that_is_off_is_away_and_nothing_is_made_in_its_place(root):
    if os.name == "nt":
        off = next(Path(f"{letter}:/library") for letter in "QWYZXVUTSRPONMLKJIHG" if not os.path.exists(f"{letter}:/"))
        with pytest.raises(files.Refused) as refused:
            files.check_place(off, False)
        assert refused.value.fault.kind == "away"
    assert _refused(root / "moved here", known=True).kind == "away" and not (root / "moved here").exists()
    with opened(root / "moved here"):                    # control: a place where none ever was
        pass


def test_a_full_drive_stops_the_scan_and_the_heart_comes_through_when_there_is_room(root):
    """SQLite is told that the drive ends here. The heart's own third try finds room, as if the listener had made some."""
    with opened(root) as store:
        pages = store("write", "heart", lambda library: library.execute(f"PRAGMA max_page_count={files.one(library, 'PRAGMA page_count')}").fetchone()[0]).value
        scanned = store.bring("scan", add(1, 400))
        assert scanned.fault.kind == "full" and store.heard == ["full"] and store("ask", batches).value == set()
        tries = []

        def heart(library):
            tries.append(1)
            if len(tries) == 3:
                library.execute(f"PRAGMA max_page_count={pages + 10_000}")
            return add(2, 400)(library)

        assert store("write", "heart", heart).fault is None and len(tries) == 3
        assert store.heard == ["full", ""] and store.get("SELECT DISTINCT batch FROM song") == [(2,)]
        assert store.bring("scan", add(3)).fault is None


def test_too_little_room_for_a_copy_is_said_before_anything_is_written(root, monkeypatch):
    _filled(root)
    before = _state(root)
    real = shutil.disk_usage
    monkeypatch.setattr(shutil, "disk_usage", lambda path: real(path)._replace(free=20_000))
    fault = _refused(root, library=NEXT)
    assert fault.kind == "room" and " 1 MB" in fault.sentence and _state(root) == before
    with opened(root) as store:
        assert store("copy_now").fault.kind == "room" and not files.copies(root)
        monkeypatch.undo()
        assert store("copy_now").fault is None           # control


def test_a_lock_of_another_program_is_waited_out_by_a_heart(root):
    with opened(root) as store, closing(sqlite3.connect(root / "library.db", autocommit=True, check_same_thread=False)) as other:
        other.execute("BEGIN IMMEDIATE")
        threading.Timer(1.0, other.execute, ("ROLLBACK",)).start()
        assert store("write", "heart", add(1)).fault is None and store("ask", batches).value == {1}


# -- Forms ---------------------------------------------------------------------------------------------------------------

def _stops(library: sqlite3.Connection) -> None:
    library.execute("DROP TABLE list")
    raise KeyError("in the middle")


BAD_STEPS = {
    "loses a row": SECOND + "DELETE FROM own WHERE song = 3;",
    "loses a table": SECOND + "DROP TABLE own;",
    "gives up in the middle": _stops,
    "is no SQL in the middle": "CREATE TABLE more (x INTEGER) STRICT; CREATE TABLE list (again INTEGER);",
    "points at nothing": SECOND + "INSERT INTO own (song) VALUES (999); DELETE FROM own WHERE song = 3;",
}


@pytest.mark.parametrize("step", BAD_STEPS.values(), ids=BAD_STEPS)
def test_a_step_that_loses_one_row_is_refused_and_undone(root, step):
    _filled(root)
    before = _state(root)
    assert _refused(root, library=LIBRARY._replace(steps=(*LIBRARY.steps, Step(step)))).kind == "form"
    assert _state(root) == before and not files.copies(root)
    with opened(root) as store:                          # the version before goes on
        assert store("write", "heart", add(8)).fault is None


def test_control_a_step_that_loses_nothing_is_taken_and_the_form_before_it_is_kept(root):
    _filled(root)
    with opened(root, NEXT) as store:
        assert store.opened.form == 2 and store.get("SELECT form, app FROM step") == [(1, "tests"), (2, "tests")]
        assert store.get("SELECT count(*), count(rating) FROM own") == [(3 * BATCH, 0)]
    copy, = files.copies(root)
    assert copy.why == "before" and look(copy.path, "PRAGMA user_version") == [(1,)]
    # The count is what finds it: where no table is named as the listener's, the same loss goes through.
    careless = LIBRARY._replace(steps=(*NEXT.steps, Step("DELETE FROM own WHERE song = 3")), own=())
    with opened(root, careless) as store:
        assert store.get("SELECT count(*) FROM own") == [(3 * BATCH - 1,)]


# -- Copies and upkeep ---------------------------------------------------------------------------------------------------

def test_a_copy_a_week_if_something_changed_and_three_are_kept(root, monkeypatch):
    """A clock that is put back gives one copy more and then goes on; it neither stops them nor makes one at every quiet moment."""
    now = [time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))]
    monkeypatch.setattr(files.time, "time", lambda: now[0])

    class Clock(files.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(now[0])

    monkeypatch.setattr(files, "datetime", Clock)
    done = []
    with opened(root) as store:
        assert store("upkeep").value == []               # nothing of the listener's: nothing to keep
        for days, act in ((0, add(1)), (3, add(2)), (5, None), (8, None), (8, add(3)), (8, add(4)), (8, add(5)), (-400, None), (0, None),
                          (8, add(6)), (1, None)):
            now[0] += days * 86400
            if act:
                store("write", "heart", act)
            done.append(store("upkeep").value)
        kept = files.copies(root)
    yes, no = ["copy"], []
    assert done == [yes, no, yes, no, yes, yes, yes, no, no, yes, no]
    assert len(kept) == files.KEPT and [copy.number for copy in kept] == sorted((copy.number for copy in kept), reverse=True)
    assert look(kept[0].path, "SELECT max(batch) FROM song") == [(6,)]


def test_a_copy_given_back_is_another_edition_and_what_hangs_on_numbers_goes(root):
    with opened(root) as store:
        store("write", "heart", add(1))
        store("write", "measured", lambda derived: derived.executescript("INSERT INTO sound VALUES (x'01', -9.0)"))
        store("write", "measured", lambda derived: derived.execute("INSERT INTO album_sound VALUES (1, -9.0)"))
        copy = store("copy_now").value
        store("write", "heart", add(2))
        (offered, held), = store("copies").value[0]
        assert offered.path == copy and store("copies").value[1]["own"] - held["own"] == BATCH      # what it lacks
        before, after = store.opened, store("give_back", offered).value
        assert after.edition != before.edition and store("ask", batches).value == {1}
        assert store.get("SELECT (SELECT count(*) FROM sound), (SELECT count(*) FROM album_sound)") == [(1, 0)]
        again = next(one for one in files.copies(root) if one.path != copy)                          # the one before is a copy now
        assert store("give_back", again).fault is None and store("ask", batches).value == {1, 2}
        assert copy.exists()


def test_what_can_be_made_again_never_keeps_the_library_shut(root):
    _filled(root)
    (root / "derived.db").write_bytes(b"rubbish" * 999)
    with opened(root) as store:
        assert store("write", "cover", lambda derived: derived.execute("INSERT INTO album_sound VALUES (1, 0)")).fault is None
    assert len(list((root / "copies").glob("derived.*.aside.*.db"))) == 1
    with closing(files.connect(root / "derived.db")) as derived:
        derived.executescript("PRAGMA user_version=9; UPDATE library SET reads_from=9, writes_from=9")
    newer = (root / "derived.db").read_bytes()
    with opened(root) as store:
        assert store("write", "cover", lambda derived: derived.execute("INSERT INTO album_sound VALUES (2, 0)")).fault is None
        assert store.get("SELECT album FROM derived.album_sound") == [(2,)]
    assert (root / "derived.db").read_bytes() == newer and (root / "derived.older.db").exists()
    for file in root.glob("derived*.db"):
        file.unlink()
    with opened(root) as store:
        assert store("ask", batches).value == {0, 1, 2}


def test_a_page_of_it_that_went_bad_costs_what_was_measured_and_nothing_else(root):
    with opened(root) as store:
        store("write", "heart", add(1))
        store("write", "measured", lambda derived: derived.execute(
            "INSERT INTO sound WITH n (x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n LIMIT 3000) SELECT randomblob(40), x FROM n"))
    data = (root / "derived.db").read_bytes()
    (root / "derived.db").write_bytes(data[:20480] + os.urandom(len(data) - 20480))

    def piece(derived):
        derived.execute("SELECT sum(loudness) FROM sound").fetchone()
        derived.execute("INSERT INTO sound VALUES (x'02', 0)")

    with opened(root) as store:
        assert store.bring("measured", piece).fault is None
        assert store.get("SELECT count(*) FROM derived.sound") == [(1,)] and store("ask", batches).value == {1} and store.heard == []


def test_a_piece_that_fails_by_its_own_fault_is_not_tried_again(root):
    """Nor does its name for the trouble, which may be a path, get into an answer. Control: what the disk refuses is tried again."""
    def piece(library):
        add(1)(library)
        raise FileNotFoundError("D:/Music/secret.mp3")

    with opened(root) as store:
        fault = store("write", "heart", piece).fault
        assert fault.kind == "failed" and "secret" not in fault.sentence and store("ask", batches).value == set()


def test_empty_pages_are_given_back_in_quiet_and_not_twice_in_a_month(root, monkeypatch):
    monkeypatch.setattr(files, "SMALL_PAGES", 20)
    monkeypatch.setattr(files, "copy_is_due", lambda *_: False)
    with opened(root) as store:
        store("write", "heart", add(1, 2000))
        assert store("upkeep").value == []               # control: nothing is empty
        store("write", "clear", lambda library: library.execute("DELETE FROM song WHERE id > 20"))
        store("write", "heart", add(2))
        pages = store.get("PRAGMA page_count")[0][0]
        assert store("upkeep").value == ["rewrite"] and 2 * store.get("PRAGMA page_count")[0][0] < pages
        assert store.get("SELECT count(*) FROM own") == [(20 + BATCH,)]
        store("write", "heart", add(3, 2000))
        store("write", "clear", lambda library: library.execute("DELETE FROM song WHERE batch = 3"))
        assert store("upkeep").value == []


def test_a_page_that_went_bad_is_found_after_an_end_that_was_none(root):
    """Nothing long is done at a start: the file is looked through afterwards, in quiet. Control: after a good end it is not."""
    _filled(root / "a")
    with opened(root / "a") as store:
        store("write", "heart", add(50, 2000))
    data = bytearray((root / "a/library.db").read_bytes())
    bad = len(data) // 4096 // 2 * 4096
    data[bad:bad + 4096] = os.urandom(4096)
    (root / "a/library.db").write_bytes(data)
    with opened(root / "a") as store:
        store.get("SELECT 1")
        assert store.heard == []
        shutil.copytree(root / "a", root / "b", ignore=shutil.ignore_patterns("*.lock"))
        with closing(sqlite3.connect(root / "b/library.db", autocommit=True)) as library:
            library.execute("UPDATE list SET name = 'x'")
            shutil.copytree(root / "b", root / "c", ignore=shutil.ignore_patterns("*.lock", "*-shm"))
    with opened(root / "c") as store:
        assert not store.opened.whole
        until = time.monotonic() + 30
        while not store.heard and time.monotonic() < until:
            store.get("SELECT 1")
            time.sleep(0.01)
        assert store.heard == ["broken"] and store("write", "heart", add(1)).fault.kind == "broken"


# -- Readers --------------------------------------------------------------------------------------------------------------

def test_a_question_left_half_read_does_not_hold_the_journal(root, monkeypatch):
    """Control: a cursor of an ordinary connection does, and the cut says so."""
    with opened(root) as store:
        store("write", "heart", add(1, 500))
        half = store("ask", lambda library: library.execute("SELECT * FROM song")).value
        with pytest.raises(sqlite3.ProgrammingError):
            half.fetchone()
        monkeypatch.setattr(store_module, "QUESTION_S", 0.3)
        endless = "WITH RECURSIVE n (x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT max(x) FROM n"
        began = time.perf_counter()
        assert store("ask", lambda library: library.execute(endless).fetchone()).fault.kind == "slow" and time.perf_counter() - began < 5
        assert store.get("SELECT count(*) FROM song") == [(500,)]
    with closing(files.connect(root / "library.db")) as library, closing(files.connect(root / "library.db", "ro")) as reader:
        journal = Journal(root / "library.db")
        journal.begin()
        for held in (True, False):
            library.execute("UPDATE list SET name = 'x'")
            library.execute("INSERT INTO list (name) VALUES ('y')")
            if held:
                cursor = reader.execute("SELECT * FROM song")
                cursor.fetchone()
                library.execute("INSERT INTO list (name) VALUES ('z')")
            journal.written("list")
            journal.cut(library)
            assert (journal.pages > 0) is held
            cursor.close()
        journal.shut(reader)


def test_while_a_question_holds_the_journal_the_scan_waits_outside_and_the_heart_does_not(root, monkeypatch):
    monkeypatch.setattr(store_module, "JOURNAL_MOST", 60_000)
    with opened(root) as store:
        store("write", "heart", add(1))
        go, reads = threading.Event(), threading.Event()
        store.store.ask(lambda library: (library.execute("SELECT count(*) FROM song").fetchone(), reads.set(), go.wait()), lambda answer: None)
        reads.wait()
        scanned = [store.bring("scan", add(n, 100)).fault for n in range(2, 12)]
        assert scanned[0] is None and scanned[-1].kind == "held"
        assert store("write", "heart", add(99)).fault is None
        go.set()
        store.get("SELECT 1")
        assert store.bring("scan", add(100)).fault is None           # control: nobody holds it now


# -- The brake ------------------------------------------------------------------------------------------------------------

def _circle(store: Asked, songs: int, rounds: int, hearts: bool = True) -> tuple[int, files.Fault | None]:
    """A scan that writes the same songs again and again, and a heart after each round."""
    for turn in range(rounds):
        answer = store.bring("scan", lambda library: library.execute("UPDATE song SET title = title || ?", (str(turn % 10),)),
                                            songs=range(songs))
        if hearts:
            assert store("write", "heart", add(1000 + turn), songs=(turn,)).fault is None
        if answer.fault:
            return turn, answer.fault
    return rounds, None


def test_a_scan_that_writes_in_a_circle_is_stopped_and_named_and_the_hearts_stay(root, monkeypatch, caplog):
    with opened(root / "a") as store, caplog.at_level(logging.WARNING):
        store.bring("scan", add(1, 60), songs=range(60))
        turns, fault = _circle(store, 60, 2000)
        assert fault is not None and fault.kind == "stopped" and store.heard == ["stopped"]
        assert turns > 20                                # it is a brake on a circle and not on a scan
        line, = (record.getMessage() for record in caplog.records if "stops until" in record.getMessage())
        assert line.startswith("[LIBRARY] scan stops") and re.search(r"heart [\d.]+ [kM]B", line) and "a song" not in line
        assert store.store._brake.written["scan"] < 2 * (FREE + 60 * EVENTS["scan"].song)
        assert store.bring("moved", add(2)).fault is None            # another work is not its fault
        assert len(store.get("SELECT DISTINCT batch FROM song WHERE batch >= 1000")) == turns + 1
    # Control: without a measure the same circle goes on.
    monkeypatch.setitem(writes.EVENTS, "scan", Event(song=10**9))
    with opened(root / "b") as store:
        store.bring("scan", add(1, 60), songs=range(60))
        assert _circle(store, 60, turns + 20, hearts=False) == (turns + 20, None)


def test_the_measure_goes_by_songs_by_days_and_by_a_clock_nobody_puts_back(caplog):
    now = [0.0]

    def brake(**sizes) -> Brake:
        return Brake(lambda which: sizes.get(which, 0), lambda: now[0])

    each = EVENTS["scan"].song
    first = brake()                                      # a first scan of 200,000 songs, at twice what was measured
    assert not any(first.charge("scan", 500 * 74 * KB, range(n * 500, n * 500 + 500)) for n in range(400))
    fair = brake()                                       # every song once, a great library
    assert not any(fair.charge("scan", 500 * each, range(n * 500, n * 500 + 500)) for n in range(100)) and not fair.stopped
    circle = brake()                                     # the same bytes, always for the same songs
    assert [circle.charge("scan", 500 * each, range(500)) for _ in range(3)] == [False, True, False] and circle.stopped == {"scan"}
    new = brake()                                        # a circle that gives its songs ever new names is over within the day
    assert any(new.charge("moved", 500 * each, range(n * 500, n * 500 + 500)) for n in range(200))
    days = brake()                                       # the same songs once a day
    for _ in range(30):
        assert not days.charge("scan", 500 * each, range(500))
        now[0] += writes.DAY_S + 1
    slow = brake()                                       # a circle that takes its time is over within the day
    stopped = []
    for _ in range(24):
        stopped.append(slow.charge("scan", 200 * each, range(500)))
        now[0] += 3600
    over = brake()                                       # a day is over, and the last pages of its songs go into the file only now
    assert not over.charge("measured", 300 * 40 * KB, range(300))
    now[0] += writes.DAY_S + 1
    assert not over.charge("measured", 300 * 40 * KB) and not over.charge("measured", 40 * KB, (301,)) and not over.stopped
    assert True in stopped
    hand = brake()                                       # never held back, and the log says it once a day
    with caplog.at_level(logging.WARNING):
        caplog.clear()
        assert not any(hand.charge("played", 48 * KB, (1,)) for _ in range(3000)) and not hand.stopped
        assert len(caplog.records) == 1 and "played goes on" in caplog.records[0].getMessage()
    copy = brake(library=10 * MB)
    assert [copy.charge("copy", 10 * MB) for _ in range(5)] == [False] * 4 + [True]


def test_our_count_is_what_the_system_says(root):
    """A process of its own scans, gives hearts, makes a copy and shuts. Control: the journal without what goes into the file is
    far from it."""
    process = start("count", root)
    system, *ours = _over(process).split()
    counted = {name: int(bytes_) for name, bytes_ in (part.split("=") for part in ours)}
    print(f"\nthe system says {int(system)}, we counted {sum(counted.values())}: {counted}")
    assert abs(sum(counted.values()) / int(system) - 1) < 0.02 and set(counted) == {"scan", "heart", "kept"}
    with closing(files.connect(root / "library.db")) as library:
        before, journal, only = system_says(), Journal(root / "library.db"), 0
        journal.begin()
        cut = 0
        for n in range(20):
            library.execute("BEGIN")
            add(500 + n, 200)(library)
            library.execute("COMMIT")
            only += journal.written("scan")
            if n % 10 == 9:                              # the journal begins anew behind a cut
                cut += sum(journal.cut(library).values())
        whole, system = only + cut, system_says() - before
        journal.shut(library)
    assert abs(whole / system - 1) < 0.02 < 0.05 < abs(only / system - 1)


def test_the_table_of_events_in_the_plan_is_the_table_in_the_code():
    """Each row names its event and its measure. Control: a changed number and a row less are found."""
    page = (on_d.ROOT / "Docs/Future_Work/ShittyMusicPlayer/Workspace.md").read_text(encoding="utf-8")

    def rows(text: str) -> dict[str, Event]:
        found = {}
        for line in text.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) == 5 and (name := re.fullmatch(r"`(\w+)`", cells[1])):
                number = {unit: int(amount) for amount, unit in re.findall(r"(\d+) (kB a song|MB a day|times? the file)", cells[2])}
                found[name[1]] = Event(number.get("kB a song", 0) * KB, number.get("times the file", 0) + number.get("time the file", 0),
                                       number.get("MB a day", 0) * MB, "never held back" in cells[2], "flushed" in cells[2],
                                       "derived" if "`derived.db`" in cells[3] else "library")
        return found

    assert rows(page) == EVENTS
    assert rows(page.replace("100 kB a song", "101 kB a song")) != EVENTS
    assert rows("\n".join(line for line in page.splitlines() if "`heart`" not in line)) != EVENTS


# -- What the audit found ----------------------------------------------------------------------------------------------------

def test_a_damaged_copy_is_that_copys_fault_and_never_the_librarys(root, monkeypatch):
    """At upkeep a new one is made; given back, it is refused with its own sentence, and so is one that is gone."""
    with opened(root) as store:
        store("write", "heart", add(1))
        assert store("upkeep").value == ["copy"]
        copy, = files.copies(root)
        copy.path.write_bytes(copy.path.read_bytes()[:20480] + os.urandom(20480))
        monkeypatch.setattr(files, "WEEK_S", -10**9)
        assert store("upkeep").value == ["copy"] and store.heard == []
        assert store("give_back", copy).fault.kind == "copy" and store("write", "heart", add(2)).fault is None
        copy.path.unlink()
        assert store("give_back", copy).fault.kind == "copy" and store("ask", batches).value == {1, 2} and store.heard == []


def test_a_copy_is_charged_what_it_wrote_and_three_before_something_big_stop_nothing(root):
    """Control: the one that is made in quiet has its measure still."""
    with opened(root) as store:
        store("write", "heart", add(1, 8000))
        real, calls = store.store._reader.called, [0]
        store.store._reader.called = lambda: True        # somebody asks at once, each time
        for _ in range(3):
            assert store("upkeep").fault.kind == "slow"
        store.store._reader.called = real
        assert store("upkeep").value == ["copy"] and store.heard == []
        for _ in range(4):
            assert store("copy_now").fault is None
        assert store.heard == [] and calls and not store.store._brake.stopped
        size = files.copies(root)[0].size
        assert 4 * size <= store.store._brake.written["kept"] <= 4.1 * size


@pytest.mark.skipif(os.name == "nt", reason="Windows lets nobody take a folder away from under an open file")
def test_a_drive_that_goes_and_comes_back_keeps_the_heart_and_the_lock(root):
    """A folder moved away and back stands for it. Nobody else can write meanwhile, and nothing is called damaged."""
    with opened(root / "a") as store:
        store("write", "heart", add(1))
        os.rename(root / "a", root / "off")
        shutil.copytree(root / "off", root / "back")     # other files of the same content, as after a new mount
        over = threading.Event()
        store.store._is_open = False                     # the first error of the disk
        store.store.write("heart", add(2), lambda answer: over.set())
        assert not over.wait(0.5)
        os.rename(root / "back", root / "a")
        assert over.wait(20) and store("open").fault is None
        second = Asked(root / "a")
        assert second("open").fault.kind == "open"
        second.close()
        assert store("ask", batches).value == {1, 2} and "broken" not in store.heard


def test_after_an_error_of_the_disk_all_is_opened_anew_lock_included(root, monkeypatch):
    """The same on both systems, with an error that a dead drive gives. While it is off another program may take the library: then it
    is refused here, and it comes back by itself."""
    with opened(root) as store:
        store("write", "heart", add(1))
        dead, real, off = store.store._writing["library"], files.check_place, [True]
        monkeypatch.setattr(store.store, "_try", lambda act, event, t=store.store._try: t(act, event)
                            if store.store._writing.get("library") is not dead else store_module.Answer(fault=files.Refused("disk", root).fault))
        monkeypatch.setattr(files, "check_place", lambda *them: real(*them) if not off[0] else (_ for _ in ()).throw(files.Refused("away", root)))
        over = threading.Event()
        store.store.write("heart", add(2), lambda answer: over.set())
        assert not over.wait(0.3)
        off[0] = False
        assert over.wait(20) and store("ask", batches).value == {1, 2}
        assert _refused(root).kind == "open" and "broken" not in store.heard
        for ask in (("open",), ("give_back", None)):     # a lock that lay on the drive that went keeps nobody out: it is taken anew
            lock, store.store._is_open = store.store._lock, False
            assert store(*ask).fault is None and store.store._lock is not lock
        assert _refused(root).kind == "open"


def test_an_error_that_nobody_expected_ends_no_thread(root, monkeypatch):
    with opened(root) as store:
        store("write", "heart", add(1))
        real, once = Journal.written, [True]

        def written(self, *them):
            if once:
                once.clear()
                raise OSError(22, "a device which does not exist")
            return real(self, *them)

        monkeypatch.setattr(Journal, "written", written)
        assert store("write", "heart", add(2)).fault.kind == "failed" and store.heard == ["failed"]
        assert store("write", "heart", add(3)).fault is None and store.bring("scan", add(4), range(5)).fault is None
        assert store("ask", batches).value >= {1, 3, 4} and store.heard == ["failed", ""]

        class Dead:                                      # its drive is gone: it cannot even be closed
            def __init__(self, file):
                self.file = file

            def __getattr__(self, name):
                return getattr(self.file, name)

            def close(self):
                self.file.close()
                raise OSError(22, "a device which does not exist")

        for journal in store.store._journals.values():
            journal._open = journal._open and Dead(journal._open)
    with opened(root):                                   # the end came, and the lock went with it
        pass


@pytest.mark.skipif(os.name != "nt", reason="only Windows lets one program lock another out")
def test_held_after_it_was_rewritten_it_opens_by_itself(root, monkeypatch):
    monkeypatch.setattr(files._patiently, "__defaults__", (0.2,))
    monkeypatch.setattr(files, "rewrite_is_due", lambda connection: True)
    monkeypatch.setattr(files, "copy_is_due", lambda *_: False)
    with opened(root) as store:
        store("write", "heart", add(1))
        real, held = files.rewrite, threading.Event()
        monkeypatch.setattr(files, "rewrite", lambda *them: (real(*them), threading.Timer(1.5, _hold(root / "library.db")).start(), held.set()))
        store.store.upkeep()
        assert held.wait(20)
        assert store("write", "heart", add(2)).fault is None and store("ask", batches).value == {1, 2}


def test_an_act_for_the_library_before_is_not_done_on_the_one_that_was_given_back(root):
    """A heart and a scanner's piece that wait behind it. Control: once the caller has heard of it, they are done."""
    with opened(root) as store:
        store("write", "heart", add(1))
        copy = store("copy_now").value
        store("write", "heart", add(2))
        faults, before, stands, go = [], store.opened.edition, threading.Event(), threading.Event()
        store.store.write("heart", lambda library: (stands.set(), go.wait()))
        stands.wait()
        given = threading.Thread(target=lambda: faults.append(store("give_back", next(one for one in files.copies(root) if one.path == copy)).fault))
        given.start()
        while not store.store._writer._soon:
            time.sleep(0.001)
        store.store.write("heart", add(3), lambda answer: faults.append(answer.fault.kind))
        go.set()
        given.join()
        assert sorted(faults, key=str) == [None, "other"]
        assert store.store.write_and_wait("scan", add(4), songs=(1,), edition=before).fault.kind == "other"
        assert store.bring("scan", add(5), (1,)).fault is None and store("ask", batches).value == {1, 5}


def test_what_is_lost_at_the_end_is_said_with_its_number(root):
    with opened(root) as store:
        pages = store.get("PRAGMA page_count")[0][0]
        store("write", "heart", lambda library: library.execute(f"PRAGMA max_page_count={pages}").fetchone() and None)
        faults = []
        for n in range(20):
            store.store.write("heart", add(n, 400), lambda answer: faults.append(answer.fault.kind))
        while "full" not in store.heard:
            time.sleep(0.01)
    assert faults == ["lost"] * 20 and store.heard[-1] == "lost" and store.store._lost == 20


def test_with_little_room_only_the_hand_writes(root, monkeypatch):
    with opened(root) as store:
        monkeypatch.setattr(store_module, "ROOM_LEFT", 10**18)
        assert store.bring("scan", add(1), (1,)).fault.kind == "full" and store("write", "heart", add(2)).fault is None
        assert store.heard == ["full"]
        monkeypatch.setattr(store_module, "ROOM_LEFT", 0)
        assert store.bring("scan", add(1), (1,)).fault is None and store.heard == ["full", ""]


def test_damage_that_was_found_is_known_at_the_next_start_and_a_search_index_is_none(root):
    words = Step("CREATE VIRTUAL TABLE words USING fts5 (title, content='', contentless_delete=1)")

    def make(library):
        library.execute("DROP TABLE words")
        library.execute(words.make)
        library.execute("INSERT INTO words (rowid, title) SELECT id, title FROM song")

    form = LIBRARY._replace(steps=(*LIBRARY.steps, words), again=("words",), make_again=make)
    search = lambda library: library.execute("SELECT count(*) FROM words WHERE words MATCH 'song'").fetchone()       # noqa: E731
    for what, bad in (("UPDATE words_data SET block = x'FFFFFFFFFF' WHERE id = 10", False), (None, True)):
        folder = root / str(bad)
        with opened(folder, form) as store:
            store("write", "heart", add(1, 2000))
            store("write", "heart", make)
            if what:
                store("write", "heart", lambda library: library.execute(what))
                assert store("ask", search).value == (2000,) and store.heard == []
        if bad:
            data = bytearray((folder / "library.db").read_bytes())
            at = len(data) // 8192 * 4096
            data[at:at + 8192] = os.urandom(8192)
            (folder / "library.db").write_bytes(data)
            with opened(folder, form) as store:
                store("ask", lambda library: library.execute("SELECT sum(length(title)), sum(length(by_title)) FROM song, own").fetchall())
                store("ask", lambda library: library.execute("PRAGMA integrity_check").fetchall())
                store("write", "heart", lambda library: library.execute("DELETE FROM song"))
                assert store.heard == ["broken"]
            store = Asked(folder, form)                  # at once, and not when a list meets the page
            assert store("open").fault is None and store.heard == ["broken"]
            assert store("write", "heart", add(9)).fault.kind == "broken"
            assert store("give_back", None).fault is None and store("write", "heart", add(9)).fault is None
            store.close()


def test_what_can_be_made_again_is_done_without_when_it_cannot_be_had(root, monkeypatch):
    _filled(root)
    real = files.bring
    monkeypatch.setattr(files, "bring", lambda folder, form, **more: real(folder, form, **more) if form.own else (_ for _ in ()).throw(
        PermissionError(13, "held")))
    with opened(root) as store:
        assert store("write", "heart", add(7)).fault is None and store.get("SELECT count(*) FROM derived.sound") == [(0,)]
        assert store.bring("measured", lambda derived: None, (1,)).fault.kind == "held"


def test_the_journal_of_a_broken_library_survives_an_exchange_that_fails(root, monkeypatch):
    _filled(root / "a")
    with opened(root / "a") as store:
        store("write", "heart", add(9, 300))
        shutil.copytree(root / "a", root / "b", ignore=shutil.ignore_patterns("*-shm", "*.lock"))
    (root / "b/library.db").write_bytes(os.urandom(40_000))
    before = _state(root / "b")

    def refused(new, path):
        raise OSError(22, "no")

    monkeypatch.setattr(files, "replace_durable", refused)
    store = Asked(root / "b")
    assert store("give_back", None).fault is not None
    store.close()
    assert _state(root / "b") == before


def test_a_name_that_no_step_makes_is_refused(root):
    assert _refused(root, library=LIBRARY._replace(own=("own", "lst"))).kind == "form"


def test_a_big_transaction_that_is_taken_back_is_counted_each_time(root):
    def piece(library):
        library.execute("PRAGMA cache_size=-500")
        add(1, 12_000)(library)
        raise KeyError

    with opened(root) as store:
        kinds = [store.bring("scan", piece, (1,)).fault.kind for _ in range(6)]
        assert kinds[0] == "failed" and kinds[-1] == "stopped"                      # a circle of them comes to its end


@pytest.mark.skipif(os.name == "nt", reason="a name that is no text is Linux's alone")
def test_a_folder_whose_name_is_no_text_has_copies_and_forms(root):
    folder = Path(os.fsdecode(os.fsencode(str(root)) + b"/caf\xe9 %41"))
    with opened(folder) as store:
        store("write", "heart", add(1))
        assert store("copy_now").fault is None
    with opened(folder, NEXT) as store:
        assert store.opened.form == 2


# -- The listener's hand under a scan --------------------------------------------------------------------------------------

def _under_a_scan(store: Asked, piece: int, pieces: int) -> list[float]:
    """Milliseconds until a heart is answered while a scan brings piece after piece."""
    times, over = [], threading.Event()

    def scan() -> None:
        for n in range(pieces):
            if store.bring("scan", add(n + 1, piece), songs=range(n * piece, n * piece + piece)).fault:
                break
        over.set()

    scanner = threading.Thread(target=scan)
    scanner.start()
    time.sleep(0.02)
    while not over.is_set():
        began = time.perf_counter()
        assert store("write", "heart", lambda library: library.execute("UPDATE own SET liked = 1 WHERE song = 1"), songs=(1,)).fault is None
        times.append(1000 * (time.perf_counter() - began))
        time.sleep(0.0005)
    scanner.join()
    return times


def test_a_heart_goes_between_two_pieces_of_a_scan(root, monkeypatch):
    """Control: the same songs in one piece keep it waiting."""
    monkeypatch.setattr(store_module, "JOURNAL_CUT", 4 * MB)
    with opened(root) as store:
        store("write", "heart", add(0))
        times = _under_a_scan(store, 500, 40)
        print(f"\n{len(times)} hearts under a scan of 20,000 songs: median {statistics.median(times):.1f} ms, 95 % "
              f"{sorted(times)[int(0.95 * len(times))]:.0f}, slowest {max(times):.0f}")
        assert len(times) > 20 and statistics.median(times) < 50
        assert statistics.median(_under_a_scan(store, 25_000, 1)[:1]) > 50


def test_what_a_hand_did_goes_before_all_that_a_scan_has_brought(root):
    """Control: two hands come in their own order."""
    order, over = [], threading.Event()
    with opened(root) as store:
        for n in range(20):
            store.store.write("scan", lambda library, n=n: (time.sleep(0.02), order.append(n)), lambda answer: len(order) == 23 and over.set())
        for name in "abc":
            store("write", "heart", lambda library, name=name: order.append(name))
        assert over.wait(30)
    hands = [order.index(name) for name in "abc"]
    assert hands == sorted(hands) and hands[-1] < 8 and [n for n in order if isinstance(n, int)] == list(range(20))


def test_what_is_told_can_be_sent_over_the_pipe():
    """Every kind has a sentence that says what to do, and none speaks of the machine room."""
    for kind, sentence in files.SENTENCES.items():
        said = files.Refused(kind, "D:/Music", 3).fault
        assert json.dumps(said) and "{" not in said.sentence and sentence.endswith(".")
        assert not re.search(r"SQL|database|journal|WAL|lock|transaction|None", said.sentence, re.I)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))
