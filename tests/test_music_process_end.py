"""How the player's process ends: asked to by Windows, in the middle of its work, in the middle of a write, and for another version
(``Music_Process.md``, 7 and 8 A). Real processes that play into memory, as in ``test_music_process.py``."""
from __future__ import annotations

import ctypes
import subprocess
import threading

import psutil
import pytest

from core.music_link import client as client_module
from core.music_link import words
from core.product import DASHBOARD, PLAYER
from tests._music_process import (  # noqa: F401  (the fixtures and the mark are for pytest)
    WINDOWS, house, kill, let_pass, plays, pytestmark, shown_by_windows, tell_window, until,
)

on_windows = pytest.mark.skipif(not WINDOWS, reason="Windows' own way")
QUERY_END_SESSION, END_SESSION = 0x0011, 0x0016
#: A window that only hears messages, in place of the one among the others.
DEAF = "import core.windows.message_window as windows; windows.HiddenTopLevelWindow = windows.MessageOnlyWindow"


def _playing(house, product=DASHBOARD, *songs: str):
    window = house.window(product)
    window.send("open", paths=[house.songs(*(songs or ("1", "2", "3")))], play=True)
    assert window.sees(phase="playing")
    return window


def _kept_place(house) -> float:
    return house.kept("place.json").get("place", -1.0)


# Windows asks ---------------------------------------------------------------------------------------------------------------
@on_windows
def test_windows_asks_it_to_close_and_it_has_saved(house, plays):
    """As ``taskkill`` does it. That one finds a window that only hears messages as well, an installer and a sign-out do not:
    the two tests behind this have the control."""
    pid = plays.process["process"]
    plays.ask("seek", place=7.0)
    done = subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert done.returncode == 0 and house.all_gone(5)
    assert until(lambda: plays.presence == "none") and plays.reason == ""   # it has said "I end": nobody starts it again
    assert 6.9 < _kept_place(house) < 15


@on_windows
@pytest.mark.parametrize("later", (False, True), ids=("as it is", "control: it saves a moment later"))
def test_the_session_ends_and_all_is_saved_before_windows_has_its_answer(house, later):
    """Windows may end a program as soon as it has answered, so that is what happens here."""
    if later:
        house.change("import smp.host.process as process; from PySide6.QtCore import QTimer; now = process.Music._on_session_end\n"
                     "process.Music._on_session_end = lambda self: QTimer.singleShot(1000, self, lambda: now(self))")
    plays = _playing(house)
    window = shown_by_windows(plays)
    assert tell_window(window, QUERY_END_SESSION) == 1
    tell_window(window, END_SESSION, 0)                                      # somebody else has refused: the session goes on
    assert plays.ask("seek", place=8.0)["done"] and plays.state["playing"]
    tell_window(window, END_SESSION, 1)
    there = _kept_place(house) > 7.9
    for process in house.running():
        process.kill()
    if later:
        assert not there and until(lambda: plays.presence == "starting")     # and its window takes it for a crash
        assert until(lambda: plays.process)
        return
    assert there and until(lambda: plays.presence == "none") and plays.reason == "" and plays._at is client_module.At.AWAY


@on_windows
def test_a_session_that_ends_while_a_song_is_measured_blames_no_song_and_keeps_the_place(house):
    """The lock's text names the songs that are being measured, and the next start took the end for a death over them."""
    house.change("import smp.host.playback as playback, time\nfind = playback.PlaybackService._find_out\n"
                 "def slow(*how):\n    time.sleep(4)\n    find(*how)\nplayback.PlaybackService._find_out = slow")
    plays = _playing(house)
    assert plays.ask("seek", place=8.0)["done"] and until(lambda: house.kept("music.lock").get("opening"))
    tell_window(shown_by_windows(plays), END_SESSION, 1)
    for process in house.running():
        process.kill()
    assert house.all_gone(5) and until(lambda: plays.presence == "none")
    house.change()
    plays.need()
    assert until(lambda: plays.state) and plays.title == "1" and plays.state["trouble"] == "" and 7.9 < plays.state["place"]["at"] < 15


@on_windows
@pytest.mark.parametrize("deaf", (False, True), ids=("as it is", "control: a window that only hears messages"))
def test_an_installer_has_it_closed(house, deaf):
    """By Windows' Restart Manager, which Inno Setup asks: who uses these files, and close them. The file is one that only this
    process has open."""
    house.change(DEAF if deaf else "")
    plays = _playing(house)
    pid = plays.process["process"]
    plays.ask("seek", place=6.0)
    with _RestartManager(str(next((house.folder / "logs" / "music").glob("*.log")))) as manager:
        assert manager.users() == [pid]                                      # nobody else is closed here
        giving_up = threading.Timer(4, manager.cancel)
        if deaf:
            giving_up.start()
        closed = manager.close_them()
        giving_up.cancel()
    if deaf:
        assert closed != 0 and psutil.pid_exists(pid) and plays.ask("volume", volume=0.1)["done"]
        return
    assert closed == 0 and not psutil.pid_exists(pid) and 5.9 < _kept_place(house) < 15
    assert until(lambda: plays.presence == "none") and plays.reason == "" and not house.running()


class _RestartManager:
    class Process(ctypes.Structure):
        _fields_ = [("pid", ctypes.c_ulong), ("began", ctypes.c_ulong * 2), ("app", ctypes.c_wchar * 256),
                    ("service", ctypes.c_wchar * 64), ("kind", ctypes.c_int), ("status", ctypes.c_ulong), ("session", ctypes.c_ulong),
                    ("restartable", ctypes.c_int)]

    def __init__(self, file: str) -> None:
        self._system, self._session = ctypes.WinDLL("rstrtmgr"), ctypes.c_ulong()
        assert self._system.RmStartSession(ctypes.byref(self._session), 0, ctypes.create_unicode_buffer(33)) == 0
        files = (ctypes.c_wchar_p * 1)(file)
        assert self._system.RmRegisterResources(self._session, 1, files, 0, None, 0, None) == 0

    def __enter__(self) -> _RestartManager:
        return self

    def __exit__(self, *_what) -> None:
        self._system.RmEndSession(self._session)

    def users(self) -> list[int]:
        needed, count, reasons = ctypes.c_uint(), ctypes.c_uint(8), ctypes.c_ulong()
        found = (self.Process * 8)()
        assert self._system.RmGetList(self._session, ctypes.byref(needed), ctypes.byref(count), found, ctypes.byref(reasons)) == 0
        return [found[at].pid for at in range(count.value)]

    def close_them(self) -> int:
        return self._system.RmShutdown(self._session, 0, None)               # asked, and never forced

    def cancel(self) -> None:
        self._system.RmCancelCurrentTask(self._session)


# in the middle of its work --------------------------------------------------------------------------------------------------
BUSY = {
    "a folder on a drive that sleeps": "import smp.host.files as files, time; files.find = lambda *_: time.sleep(60)",
    "a song on one": "import smp.host.playback as playback, time; playback.PlaybackService._find_out = lambda *_: time.sleep(60)",
}


@pytest.mark.parametrize("waits", (False, True), ids=("as it is", "control: threads that Python waits for"))
@pytest.mark.parametrize("with_", BUSY)
def test_the_last_window_closes_while_it_is_busy(house, with_, waits):
    ordinary = "\nimport smp.host.helper as helper, threading\n" \
               "helper.Thread = lambda **how: threading.Thread(**{**how, 'daemon': False})"
    house.change(BUSY[with_] + (ordinary if waits else ""))
    window = house.window()
    assert window.ask("open", paths=[house.songs("1")], play=True)["done"]
    assert until(lambda: window.state and (window.state["queue"]["reading"] or window.state["phase"] == "playing"))
    house.close(window)
    assert house.all_gone(3 if "song" in with_ else 13) is not waits         # songs it was told "done" for are waited for, ten seconds
    for process in house.running():
        process.kill()


@pytest.mark.parametrize("player", (words.OURS, "Spotify"), ids=("asleep", "another player is chosen"))
def test_nothing_plays_by_itself_when_the_songs_are_found_that_were_looked_for(house, player):
    """A pause is for what was asked before it, too, whoever wishes it. Where our player is chosen here, its process is told that
    the PC goes to sleep."""
    gate = house.folder / "found"
    house.change("import smp.host.files as files, smp.host.process as process, pathlib, time\nfind, begin = files.find, process.Music.start\n"
                 f"gate = pathlib.Path({str(gate)!r})\ndef slow(*how):\n    while not gate.exists(): time.sleep(0.01)\n    return find(*how)\n"
                 "files.find = slow\n"
                 "from PySide6.QtCore import QTimer\nasleep = pathlib.Path(str(gate) + '.sleep')\n"
                 "choose = process.PlaybackService.choose_player\n"
                 "process.PlaybackService.choose_player = lambda self, name: (choose(self, name), name == 'smp' and process.music._on_sleep())\n"
                 "process.Music.start = lambda self: (setattr(process, 'music', self), begin(self))[1]")
    window = house.window()
    window.ask("open", paths=[house.songs("1")], play=True)
    assert window.sees(playing=True, phase="opening")                        # a face shows that Play was pressed
    window.ask("choose", player=player)
    assert window.sees(playing=False)
    gate.touch()
    assert until(lambda: window.state["song"]) and not window.state["playing"]
    let_pass(0.5)
    assert window.state["phase"] == "paused"


# in the middle of a write ---------------------------------------------------------------------------------------------------
_TRAP = """
import os, pathlib, time
import core.utils.atomic_files as atomic
import smp.host.kept as kept
trap, caught, when = pathlib.Path({trap!r}), pathlib.Path({caught!r}), {when!r}
def stay():
    caught.touch()
    while True:
        time.sleep(1)
opens, writes = os.fdopen, kept.atomic_write_bytes
class Half:
    def __init__(self, file): self.file = file
    def __enter__(self): return self
    def __exit__(self, *what): self.file.close()
    def write(self, data):
        self.file.write(data[:len(data) // 2])
        self.file.flush()
        stay()
def fdopen(*how, **more):
    file = opens(*how, **more)
    return Half(file) if when == "half of it is written" and trap.exists() else file
def at(puts):
    name = {{"all of it is written": "queue.json", "the queue is there and not its place": "place.json"}}.get(when)
    def replace(source, target, **more):
        if trap.exists() and os.path.basename(target) == name:
            stay()
        return puts(source, target, **more)
    return replace
def straight(file, data, **how):
    if not trap.exists():
        return writes(file, data, **how)
    with Half(open(file, "wb")) as into:
        into.write(data)
atomic.os.fdopen = fdopen
atomic.replace_durable, atomic.os.replace = at(atomic.replace_durable), at(os.replace)      # the queue's way, the place's
if when.startswith("control"):
    kept.atomic_write_bytes = straight
"""


@pytest.mark.parametrize(("when", "songs"), (
    ("half of it is written", 3), ("all of it is written", 3), ("the queue is there and not its place", 5),
    ("control: written over the old file", 0)))
def test_killed_in_the_middle_of_a_write_queue_and_place_are_there(house, when, songs):
    trap, caught = house.folder / "trap", house.folder / "caught"
    house.change(_TRAP.format(trap=str(trap), caught=str(caught), when=when))
    window = _playing(house)
    window.ask("next")
    assert until(lambda: window.title == "2") and window.ask("seek", place=9.0)["done"]
    window.ask("pause")
    assert until(lambda: 8.9 < _kept_place(house) < 10)
    run = window.process["run"]
    trap.touch()
    house.songs("4", "5")
    window.ask("add", paths=[str(house.folder / "music" / f"{name}.wav") for name in "45"])
    window.ask("volume", volume=0.3)
    assert until(caught.exists)
    trap.unlink()
    kill(window)
    assert until(lambda: window.process is not None and window.process["run"] != run and window.state)
    assert window.state["queue"]["count"] == songs, house.log()[-2000:]
    if songs:
        assert window.title == "2" and 8.9 < window.state["place"]["at"] < 10 and window.sees(phase="paused")
    assert not list(house.library.glob(".*.tmp")) and bool(list(house.library.glob("queue.json.unreadable-*"))) is not bool(songs)


@pytest.mark.parametrize("by_number", (False, True), ids=("as it is", "control: the higher number wins"))
def test_after_a_crash_the_new_state_counts_although_its_number_is_lower_and_a_second_crash_is_the_last(house, monkeypatch, by_number):
    if by_number:
        take = client_module.MusicClient._take

        def newest(self, message) -> None:
            if message["say"] != "state" or message["number"] > getattr(self, "_highest", 0):
                self._highest = message["number"] if message["say"] == "state" else getattr(self, "_highest", 0)
                take(self, message)

        monkeypatch.setattr(client_module.MusicClient, "_take", newest)
    window = _playing(house)
    window.ask("pause")
    for step in range(30):
        window.ask("volume", volume=step / 30)
    assert until((house.library / "place.json").is_file)
    number, run = window.state["number"], window.process["run"]
    kill(window)
    assert until(lambda: window.process is not None and window.process["run"] != run)
    if by_number:
        assert not until(lambda: window.state, 2)
        return
    assert window.sees(playing=False) and window.state["number"] < number and window.title == "1"
    kill(window)
    assert until(lambda: window.presence == "none" and "twice" in window.reason) and house.all_gone(3)


@pytest.mark.parametrize("lets_go", (False, True), ids=("as it is", "control: the lock goes before the last write is over"))
def test_on_a_slow_disk_the_next_process_waits_for_the_last_write_of_the_old_one(house, lets_go):
    """Else that write lands on what the next one has written, or was still to read."""
    hold = house.folder / "hold"
    house.change("import pathlib, time, smp.host.kept as kept\n"
                 f"writes, hold = kept.atomic_write_bytes, pathlib.Path({str(hold)!r})\n"
                 "def slow(*what, **how):\n    while hold.exists(): time.sleep(0.01)\n    writes(*what, **how)\n"
                 "kept.atomic_write_bytes, kept.LAST_WRITE_S = slow, 0.2\n" + ("kept.Kept.wait = lambda self: None" if lets_go else ""))
    first = _playing(house)
    first.ask("pause")
    first.ask("seek", place=5.0)
    assert until(lambda: _kept_place(house) == 5.0)
    first.ask("seek", place=15.0)
    hold.touch()
    house.close(first)
    assert until(lambda: "the disk has not taken" in house.log())
    second = house.window()
    second.need()
    if lets_go:
        assert until(lambda: second.state) and second.state["place"]["at"] == 5.0
        hold.unlink()
        return
    assert until(lambda: second._started is None) and second.process is None and second.presence == "starting"
    hold.unlink()
    assert second.sees(phase="paused") and second.state["place"]["at"] == 15.0 and len(house.running()) == 1


# for another version --------------------------------------------------------------------------------------------------------
NEWER = "import core.music_link.words as words; words.FULL = 2"


def _newer(house, monkeypatch, product=PLAYER):
    """A window of a later version: every process it starts is of that one, too."""
    house.change(NEWER)
    with monkeypatch.context() as patch:
        patch.setattr(words, "FULL", 2)
        return house.window(product)


@pytest.mark.parametrize("playing", (True, False), ids=("with a song playing", "without one"))
@pytest.mark.parametrize("stays", (False, True), ids=("as it is", "control: nobody asks it to make room"))
def test_the_older_process_was_first_and_a_newer_app_takes_over(house, monkeypatch, plays, playing, stays):
    """It makes room at the next song, and the newer one begins with that, by the press the old one had."""
    old = plays.process["process"]
    if not playing:
        plays.ask("pause")
        assert plays.sees(phase="paused")
    if stays:
        monkeypatch.setattr(client_module.MusicClient, "_ask_for_room", lambda self, *, now: None)
    newer = _newer(house, monkeypatch)
    if playing:
        assert until(lambda: newer.presence == "older") and newer.sees(phase="playing")
        assert newer.ask("next")["done"]
    if stays:
        assert not until(lambda: newer.presence == "here", 2) and plays.process["process"] == old
        return
    assert until(lambda: newer.process is not None and newer.process["process"] != old and newer.presence == "here")
    assert newer.sees(playing=playing) and until(lambda: newer.title == ("2" if playing else "1"))
    assert len(house.running()) == 1
    assert until(lambda: plays.presence == "newer") and plays.process["process"] == newer.process["process"]
    assert plays.ask("volume", volume=0.5)["done"] and newer.sees(volume=0.5)


@pytest.mark.parametrize("playing", (True, False), ids=("with a song playing", "without one"))
def test_the_newer_process_was_first_and_an_older_app_steers_it_and_is_told_what_it_cannot(house, monkeypatch, playing):
    newer = _newer(house, monkeypatch)
    newer.send("open", paths=[house.songs("1", "2")], play=playing)
    assert newer.sees(playing=playing) and until(lambda: newer.title == "1")
    pid, older = newer.process["process"], house.window()
    assert until(lambda: older.presence == "newer") and older.ask("volume", volume=0.5)["done"]
    answer = older.ask("repeat", repeat="all")
    assert not answer["done"] and "update" in answer["reason"] and older.sees(volume=0.5, playing=playing) and "queue" not in older.state
    assert older.ask("next")["done"] and until(lambda: newer.title == "2") and newer.sees(playing=playing)
    assert newer.process["process"] == older.process["process"] == pid and len(house.running()) == 1


@pytest.mark.parametrize("playing", (True, False), ids=("with a song playing", "without one"))
def test_what_the_older_process_does_not_know_is_done_by_the_newer_one_at_once(house, monkeypatch, plays, playing):
    """Not behind the song: somebody waits for it. The song goes on where it was."""
    plays.ask("seek", place=10.0)
    if not playing:
        plays.ask("pause")
        assert plays.sees(phase="paused")
    newer = _newer(house, monkeypatch)                                       # and it wishes before the older one has said hello
    assert newer.process is None and newer.ask("repeat", repeat="all")["done"] and newer.presence == "here" and newer.sees(playing=playing)
    assert until(lambda: newer.state["queue"]["repeat"] == "all") and newer.title == "1" and newer.state["place"]["at"] >= 9.9
    assert until(lambda: newer.state["phase"] == ("playing" if playing else "paused"))


def _finds_slowly(house):
    """Songs are found once this file is there."""
    gate = house.folder / "found"
    house.change("import smp.host.files as files, pathlib, time\nfind = files.find\n"
                 f"def slow(*how):\n    while not pathlib.Path({str(gate)!r}).exists(): time.sleep(0.01)\n    return find(*how)\nfiles.find = slow")
    return gate


def _adds_slowly(house):
    """A window with three songs, of which one plays, and two more that it was told "done" for and that are not found yet."""
    gate = _finds_slowly(house)
    gate.touch()
    window = _playing(house)
    gate.unlink()
    house.songs("4", "5")
    assert window.ask("add", paths=[str(house.folder / "music" / f"{name}.wav") for name in "45"])["done"]
    return window, gate


def test_songs_that_were_added_are_not_lost_when_a_newer_app_wants_it_at_once(house, monkeypatch):
    older, gate = _adds_slowly(house)
    pid, newer = older.process["process"], _newer(house, monkeypatch)
    assert until(lambda: newer.presence == "older")
    newer.send("repeat", repeat="all")                                       # an older one does not know it: now, and not after the song
    let_pass(3.0)                                                            # longer than an end waits for its fade
    gate.touch()
    assert until(lambda: newer.presence == "here" and newer.state) and newer.process["process"] != pid
    assert newer.state["queue"]["count"] == 5 and newer.sees(playing=True, phase="playing")


@pytest.mark.parametrize("found", (True, False), ids=("they are found", "their drive gives no answer"))
def test_songs_that_were_added_are_not_lost_when_the_last_window_closes(house, found):
    window, gate = _adds_slowly(house)
    house.close(window)
    let_pass(3.0)
    assert len(house.running()) == 1
    if found:
        gate.touch()
    assert house.all_gone(3 if found else 12) and len(house.kept("queue.json")["entries"]) == (5 if found else 3)


def test_making_room_with_a_song_that_never_ends_it_still_goes_when_nobody_is_left(house, monkeypatch):
    house.change("import smp.host.process as process; process.ALONE_S = 1")
    older = _playing(house)
    newer = _newer(house, monkeypatch)
    assert until(lambda: newer.presence == "older") and until(lambda: "makes room" in house.log())
    for window in (newer, older):
        house.close(window, failed=True)
    assert house.all_gone(8)                                                 # of a song of 30 seconds


def test_it_makes_room_only_when_the_songs_that_are_looked_for_are_there(house, monkeypatch):
    """What an older window has just opened is not lost by it, and plays in the newer process."""
    gate = _finds_slowly(house)
    older = house.window()
    older.ask("open", paths=[house.songs("1", "2")], play=True)
    pid, newer = older.process["process"], _newer(house, monkeypatch)
    assert until(lambda: newer.presence == "older") and newer.ask("volume", volume=0.5)["done"]
    let_pass(2.5)                                                            # longer than an end waits for its fade
    gate.touch()
    assert until(lambda: newer.presence == "here" and newer.state) and newer.process["process"] != pid
    assert newer.sees(playing=True, phase="playing", volume=0.5) and newer.state["queue"]["count"] == 2
