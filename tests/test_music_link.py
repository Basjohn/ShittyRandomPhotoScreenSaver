"""What goes over the pipe of the player's process, and what an app knows of a process that is not as it should be: hung, from
another session, without a folder to write to (``Music_Process.md``, 3, 6 and 7)."""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import threading
import time
from queue import Empty, SimpleQueue

import psutil
import pytest

from core.music_link import client as client_module
from core.music_link import frames, words
from core.music_link.frames import MOST, Nonsense, Reader, packed
from core.music_link.where import MusicLock, holder, lock_files
from core.product import PLAYER
from tests._music_process import ROOT, WINDOWS, house, kill, plays, processes, pytestmark as needs_the_core, until  # noqa: F401


# how a message lies on the pipe ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("message", (
    {"say": "x"}, {"say": "x", "text": "ä \U0001f3b5 \udcff \ud83c", "n": 2 ** 53, "of": [1.5, None, True]},
    {"say": "x", "paths": ["\\\"" * 300] * 9000}, {"say": "x", "text": "\n\x00" * 400_000}), ids=("small", "odd names", "backslashes", "signs"))
def test_a_message_comes_out_as_it_went_in_however_it_was_cut(message):
    data, one = packed(message), packed({"say": "behind it"})
    dice, reader, came, at = random.Random(1), Reader(), [], 0
    while at < len(data + one):
        step = dice.choice((1, 3, 4, 5, 70_000, 2_000_000))
        came += reader.feed((data + one)[at:at + step])
        at += step
    assert came == [message, {"say": "behind it"}]


def test_what_is_longer_than_a_megabyte_goes_in_parts_of_at_most_that():
    data, lengths, at = packed({"say": "x", "text": "\\" * 3_000_000}), [], 0
    while at < len(data):
        lengths.append(int.from_bytes(data[at:at + 4], "little"))
        at += 4 + lengths[-1]
    assert at == len(data) and len(lengths) > 5 and max(lengths) <= MOST


def _part(of: object, rest: object, text: object) -> bytes:
    return packed({"say": "part", "of": of, "rest": rest, "text": text})


WHOLE = (_part(1, 1, '{"say":'), _part(1, 0, '"x"}'))


@pytest.mark.parametrize("data", (
    b"\0\0\0\0", (MOST + 1).to_bytes(4, "little"), b"\5\0\0\0hello", b"\2\0\0\0[]", b"\2\0\0\0{}", b"\4\0\0\0\xff\xfe{}",
    b"\xa0\x86\1\0" + b"[" * 100_000, packed({"say": "x"})[:4] + b'{"say":1  }',
    WHOLE[0] + _part(2, 0, '"x"}'), WHOLE[0] + _part(1, 1, '"x"}'), WHOLE[0] + WHOLE[0], WHOLE[0] + packed({"say": "x"}),
    _part(1, -1, "x"), _part("1", 0, "x"), _part(True, 0, "x"), _part(1, 0.0, "x"), _part(1, 0, 7), _part(1, 0, '{"say":"x"'),
    _part(1, 0, '{"say":"part","of":1,"rest":0,"text":""}')), ids=lambda data: ascii(data[4:60]))
def test_what_is_no_message_or_a_broken_part_is_nonsense(data):
    assert Reader().feed(b"".join(WHOLE)) == [{"say": "x"}]                  # whole, the same parts are a message
    with pytest.raises(Nonsense):
        Reader().feed(data)


def test_a_message_without_an_end_is_not_gathered_for_ever(monkeypatch):
    monkeypatch.setattr(frames, "WHOLE_MOST", 1000)
    reader = Reader()
    with pytest.raises(Nonsense):
        for rest in range(50, 0, -1):
            reader.feed(_part(1, rest, "x" * 100))
    assert rest == 40


def test_each_wish_is_looked_at_before_it_is_listened_to():
    fits = {"seek": {"place": 1.5}, "volume": {"volume": 1}, "mute": {"on": False}, "choose": {"player": "smp"}, "make_room": {"now": True},
            "come_forward": {"show": "player"}, "player_window": {"on": True}, "open": {"paths": ["a"], "play": True},
            "add": {"paths": []}, "song": {"song": "x.1"}, "repeat": {"repeat": "one"}, "shuffle": {"on": True},
            "queue": {"first": 0, "most": 5}, "remove": {"songs": ["x.1"]}, "move": {"songs": ["x.1"], "before": ""}}
    for do, kind in words.WISHES.items():
        wish = {"do": do, "seen": "x.1", **fits.get(do, {})}
        assert words.refusal(wish, basic=False) is None and (words.refusal(wish, basic=True) is None) is kind.basic
        for name in kind.values:
            for broken in (None, -1, float("nan"), float("inf"), [1], [""], {}, "nonsense" if name in ("repeat", "show") else 2.5j):
                assert words.refusal({**wish, name: broken}, basic=False), (do, name, broken)
        if kind.seen:
            assert words.refusal({**wish, "seen": 1}, basic=False)
    assert words.refusal({"do": "dance"}, basic=False) and words.refusal({"do": []}, basic=False) and words.refusal({}, basic=False)


# the lock -------------------------------------------------------------------------------------------------------------------
def test_who_has_the_lock_is_told_and_never_a_stranger_who_got_its_number(house):
    first, second = MusicLock(), MusicLock()
    me = {"process": os.getpid(), "session": "", "product": "", "version": ""}
    assert first.take(me) and not second.take({**me, "process": 1}) and holder()["process"] == os.getpid()
    text = json.loads(lock_files()[0].read_bytes())
    first.release()
    assert holder() is None and second.take(me)
    second.release()
    lock_files()[0].write_text(json.dumps(text))                             # it died, and its text is still there
    assert holder() is not None
    lock_files()[0].write_text(json.dumps({**text, "since": psutil.Process().create_time() - 60}))
    assert holder() is None                                                  # this process began when that one was dead already


# a process that does not answer ---------------------------------------------------------------------------------------------
@needs_the_core
def test_it_hangs_and_that_is_said_and_its_user_has_it_started_anew(house, plays, monkeypatch):
    monkeypatch.setattr(client_module, "ANSWER_S", 1.0)
    plays.ask("seek", place=9.0)
    plays.ask("pause")
    assert until(lambda: house.kept("place.json").get("place") == 9.0)
    process = psutil.Process(plays.process["process"])
    process.suspend()
    begun, n = time.monotonic(), plays.send("volume", volume=0.2)
    assert until(lambda: plays.reason) and plays.reason == client_module.SILENT and time.monotonic() - begun >= 1.0
    assert plays.presence == "here" and plays.state is not None and process.is_running()      # nobody has killed it unasked
    process.resume()
    assert until(lambda: n in plays.answers) and plays.answers[n]["done"] and plays.reason == ""       # it was only slow
    assert until(lambda: house.kept("place.json")["volume"] == 0.2)
    process.suspend()
    n = plays.send("volume", volume=0.3)
    assert until(lambda: plays.reason)
    plays.restart()
    assert not process.is_running() and plays.reason == ""
    assert plays.sees(phase="paused", volume=0.2) and plays.title == "1" and plays.state["place"]["at"] == 9.0
    assert plays.process["process"] != process.pid and len(house.running()) == 1


@needs_the_core
@pytest.mark.parametrize("has_the_lock", (True, False))
def test_one_that_hangs_before_anybody_can_reach_it_is_found_as_well(house, monkeypatch, has_the_lock):
    """The first window has started it, the second one finds the lock taken. No window says "starting" for ever."""
    monkeypatch.setattr(client_module, "ANSWER_S", 1.0)
    monkeypatch.setattr(client_module, "START_S", 2.0)
    house.change("import time; " + ("import smp.host.process as process; process.Music.start = lambda self: time.sleep(600)"
                                    if has_the_lock else "time.sleep(600)"))
    windows = [house.window() for _ in range(2 if has_the_lock else 1)]
    for window in windows:
        window.need()
        assert window.presence == "starting" and until(house.running)
        if window is not windows[-1]:
            assert until(lambda: holder() is not None)
    for window in windows:
        assert until(lambda: window.reason) and window.reason == client_module.SILENT
    hung = [process.pid for process in house.running()]
    house.change()
    windows[-1].restart()
    for window in windows:
        assert window.sees(phase="empty") and window.presence == "here" and window.reason == ""
    assert [process.pid for process in house.running()] != hung and len(house.running()) == 1


@needs_the_core
def test_one_of_another_session_is_elsewhere(house):
    house.change("import core.music_link.words as words; words.this_session = lambda: 'another'")
    window = house.window()
    window.need()
    assert until(lambda: window.presence == "elsewhere") and window.ask("volume", volume=0.4)["done"]


@needs_the_core
def test_it_cannot_start_and_the_reason_is_told(house):
    house.change("import core.audio.core_module as module\n"
                 "def load(*how, **more): raise module.AudioCoreUnavailable('not here')\nimport smp.audio.loader as loader; loader.load = load")
    window = house.window()
    n = window.send("open", paths=["x"], play=True)
    assert until(lambda: n in window.answers) and window.presence == "none" and window.reason == words.EXITS[words.NO_CORE]
    assert window.answers[n]["reason"] == window.reason
    house.change("raise SystemExit(7)")
    window.need()
    assert until(lambda: window.reason == words.BROKEN) and not house.running()


# what it cannot keep --------------------------------------------------------------------------------------------------------
@needs_the_core
def test_without_a_folder_to_write_to_it_plays_and_says_that_nothing_is_kept(house):
    """A file stands where the library's folder would be. The lock is then one in the folder for what is temporary."""
    folder = house.library
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.write_text("in the way")
    window, other = house.window(), house.window(PLAYER)
    window.send("open", paths=[house.songs("1", "2")], play=True)
    other.need()
    for one in (window, other):
        assert one.sees(phase="playing") and "cannot be saved" in one.state["unkept"]
    assert len(house.running()) == 1 and holder()["process"] == window.process["process"]
    folder.unlink()                                                          # and the next time something is saved it can be again
    window.ask("next")
    assert window.sees(unkept="") and until(lambda: (folder / "place.json").is_file())
    for one in (window, other):
        house.close(one)
    assert house.all_gone() and len(json.loads((folder / "queue.json").read_text())["entries"]) == 2
    left = lock_files()[1]
    assert left.read_bytes() == b""
    left.unlink()


@needs_the_core
def test_a_queue_of_a_newer_version_stays_as_it_is_and_so_does_its_place(house):
    queue, place = b'{"form":99,"whatever":1}', b'{"form":1,"queue":"q","entry":3,"place":5.0,"rate":8000,"volume":0.1,"muted":false,"player":"smp"}'
    house.library.mkdir(parents=True)
    (house.library / "queue.json").write_bytes(queue)
    (house.library / "place.json").write_bytes(place)
    window = house.window()
    assert window.ask("open", paths=[house.songs("1")], play=True)["done"] and window.sees(phase="playing")
    assert "newer version" in window.state["unkept"]
    house.close(window)
    assert house.all_gone() and (house.library / "queue.json").read_bytes() == queue and (house.library / "place.json").read_bytes() == place


@needs_the_core
@pytest.mark.parametrize("broken", (b"", b"{", b'{"form":1}', b'{"form":1,"name":"q","entries":[[1]],"last":1,"source":["hand",""]}', b'["form"]'))
def test_a_queue_that_cannot_be_read_is_put_aside(house, broken):
    house.library.mkdir(parents=True)
    (house.library / "queue.json").write_bytes(broken)
    window = house.window()
    window.need()
    assert window.sees(phase="empty", unkept="") and window.ask("open", paths=[house.songs("1")], play=False)["done"]
    assert until(lambda: (house.library / "queue.json").is_file())
    aside, = house.library.glob("queue.json.unreadable-*")
    assert aside.read_bytes() == broken and len(json.loads((house.library / "queue.json").read_text())["entries"]) == 1


# news -----------------------------------------------------------------------------------------------------------------------
@needs_the_core
@pytest.mark.parametrize("keeps", (True, False), ids=("as it is", "control: news are only for those who are there"))
def test_a_window_that_comes_back_hears_what_it_has_missed_and_nothing_twice(house, keeps):
    house.change("" if keeps else "import smp.host.server as server; server.NEWS_KEPT = 0")
    away, other = house.window(), house.window(PLAYER)
    away.send("add", paths=[str(house.folder / "gone 1")])
    assert until(lambda: away.told) and until(lambda: other.process or other._call())
    seek, away._seek = away._seek, lambda: None                              # its connection is lost, and it lives on
    away._connection._socket.abort()
    for name in "23":
        other.ask("add", paths=[str(house.folder / f"gone {name}")])
    assert until(lambda: [news["names"][0][-1] for news in other.told][-2:] == ["2", "3"])
    seek()
    assert until(lambda: away.state)
    assert [news["names"][0][-1] for news in away.told] == (["1", "2", "3"] if keeps else ["1"])
    fresh = house.window()
    assert until(lambda: fresh.state) and not fresh.told                     # what was before its time is none for it


# the control program --------------------------------------------------------------------------------------------------------
@needs_the_core
def test_the_control_program_steers_a_process_that_plays_into_memory(house):
    said: SimpleQueue = SimpleQueue()
    tool = subprocess.Popen([sys.executable, str(ROOT / "tools" / "music_control.py"), "--memory", f"--log-dir={house.folder / 'logs'}",
                             house.songs("1", "2", "3")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    threading.Thread(target=lambda: [said.put(line) for line in tool.stdout], daemon=True).start()
    heard: list[str] = []

    def says(*what: str) -> bool:
        try:
            while not all(one in (heard[-1] if heard else "") for one in what):
                heard.append(said.get(timeout=20))
        except Empty:
            return False
        return True

    def types(line: str) -> None:
        tool.stdin.write(line + "\n")
        tool.stdin.flush()

    try:
        assert says("paused 1", "silent"), heard
        types("play")
        assert says("playing 1"), heard
        types("next")
        assert says("playing 2"), heard
        types("volume 0.25")
        assert says("volume 0.25"), heard
        types("queue")
        assert says("3.wav"), heard
        types("song 3")
        assert says("playing 3"), heard
        types("volume loud")
        assert says("is no number"), heard
        types("dance")
        assert says("play, pause"), heard
        types("quit")
        assert tool.wait(20) == 0 and house.all_gone()
    finally:
        tool.kill()
        tool.wait()
