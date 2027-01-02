"""The process that holds the player's music, as its windows know it (``Music_Process.md``, 8 A). Every process here is a real one,
plays into memory and works in a folder of the test's own; the fixture ends what is left and fails for it."""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest
from PySide6.QtNetwork import QLocalSocket

from core.music_link import words
from core.music_link.start import Started, command
from core.music_link.where import pipe_name
from core.process.messages import packed
from core.product import DASHBOARD, PLAYER, SCREENSAVER
from smp.audio import loader
from tests._music_process import (  # noqa: F401  (the fixtures and the mark are for pytest)
    ROOT, WINDOWS, House, house, kill, let_pass, plays, pytestmark, shown_by_windows, tell_window, until,
)


# one and never two ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("without_lock", (False, True), ids=("as it is", "control: without the lock"))
def test_two_that_start_together_are_one(house, without_lock):
    if without_lock:
        house.change("import core.music_link.where as where; where._locked = lambda _handle: True")
    for _ in range(4 if without_lock else 20):
        ended: list[int] = []
        import core.music_link.client as client

        pair = [Started(client.command("Dashboard"), ended.append) for _ in range(2)]
        until(lambda: ended, 1.5 if without_lock else 15)
        window = house.window()
        assert until(lambda: window.process is not None or window._call())
        assert ended == ([] if without_lock else [words.TAKEN]) and len(house.running()) == (2 if without_lock else 1)
        for process in house.running() if without_lock else ():
            process.kill()
        house.close(window)
        assert house.all_gone()
        until(lambda: len(ended) == 2)
        del pair


def test_two_data_folders_see_nothing_of_each_other(house, tmp_path, monkeypatch, plays):
    other = House(tmp_path / "other", monkeypatch)
    try:
        stranger = other.window()
        assert stranger.presence == "none" and stranger.ask("pause")["done"] is False
        stranger.need()
        assert stranger.sees(phase="empty") and stranger.process["process"] != plays.process["process"]
        assert stranger.ask("volume", volume=0.25)["done"] and plays.state["volume"] != 0.25 and len(other.running()) == 1
    finally:
        left = other.tidy()
        monkeypatch.setenv("APPDATA", str(tmp_path / "APPDATA"))
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "XDG_CONFIG_HOME"))
    assert not left


# its life -------------------------------------------------------------------------------------------------------------------
def test_the_last_window_ends_it_and_the_next_start_is_paused_at_its_place(house, plays):
    assert plays.ask("seek", place=12.0)["done"] and plays.ask("volume", volume=0.5)["done"]
    begun = time.monotonic()
    house.close(plays)
    assert time.monotonic() - begun < 1.0 and house.all_gone(5)
    window = house.window()
    assert window.presence == "none"                                       # looking at it starts nothing
    window.need()
    assert window.sees(phase="paused", playing=False, volume=0.5) and window.title == "1"
    assert 11.9 < window.state["place"]["at"] < 20


@pytest.mark.parametrize("taken_back", (True, False), ids=("as it is", "control: an end is an end"))
def test_a_window_that_comes_during_the_end_takes_it_back(house, taken_back):
    """The fade is made long here, so that the window surely comes in the middle of it."""
    house.change("import smp.host.process as process, smp.host.playback as playback; process.FADE_MOST_S = 4; "
                 "playback.PlaybackService.rests = False" + ("" if taken_back else "; process.Music._take_back = lambda self: None"))
    plays = house.window()
    plays.send("open", paths=[house.songs("1")], play=True)
    assert plays.sees(phase="playing")
    pid = plays.process["process"]
    other = house.window(PLAYER)
    assert until(lambda: other.process)
    house.close(plays)
    house.close(other)
    late = house.window()
    if not taken_back:
        assert until(lambda: late.presence == "none", 10) and house.all_gone()
        return
    assert late.sees(playing=True, phase="playing") and late.process["process"] == pid and "taken back" in house.log()
    house.close(late, failed=True)
    for process in house.running():                                         # its own end would wait for the long fade
        process.kill()


@pytest.mark.parametrize("waits_on", (False, True), ids=("as it is", "control: it does not ask whether anybody came"))
def test_nobody_comes_and_it_ends_by_itself(house, waits_on):
    """Whoever started it has died before its hello. The ten seconds are one here."""
    import core.music_link.client as client

    house.change("import smp.host.process as process; process.ALONE_AT_START_S = 1"
                 + ("; process.Music._on_alone = lambda self: None" if waits_on else ""))
    ended: list[int] = []
    started = Started(client.command("Dashboard"), ended.append)
    assert until(lambda: "it is there after" in house.log())
    if waits_on:
        assert not until(lambda: ended, 4)
        for process in house.running():
            process.kill()
    else:
        assert until(lambda: ended, 10) and ended == [0] and "nobody has come" in house.log()
    assert until(lambda: ended)
    del started


def test_a_window_that_dies_stops_no_song_and_the_next_one_finds_it(house, plays):
    pid = plays.process["process"]
    house.close(plays, failed=True)
    let_pass(0.5)
    window = house.window()
    assert window.sees(phase="playing", playing=True) and window.process["process"] == pid


@pytest.mark.skipif(not WINDOWS, reason="a job is Windows'")
@pytest.mark.parametrize("forbids", (False, True), ids=("free", "control: in a job nothing leaves"))
def test_the_starter_is_killed_and_the_song_goes_on(house, forbids):
    import ctypes

    from core.process import worker_lifetime

    folder = house.songs("1")
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); folder = sys.argv.pop(1)\n"
            "from PySide6.QtCore import QCoreApplication\napp = QCoreApplication([])\n"
            "from core.music_link.client import MusicClient\nfrom core.product import DASHBOARD\n"
            "sys.stdin.readline()\nclient = MusicClient(DASHBOARD, None)\nclient.send('open', paths=[folder], play=True)\n"
            "client.changed.connect(lambda: client._call() if client.process is None else client.state and "
            "client.state['phase'] == 'playing' and print('plays', flush=True))\n"
            "from PySide6.QtCore import QTimer\nlook = QTimer(interval=50)\nlook.timeout.connect(lambda: client._call())\n"
            "look.start()\napp.exec()")
    starter = subprocess.Popen([sys._base_executable, "-c", code, str(ROOT), folder, *sys.argv[1:]], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
                               env={**__import__("os").environ, "__PYVENV_LAUNCHER__": sys.executable})
    kernel32, info = worker_lifetime._kernel32(), worker_lifetime._limit_information()
    job = kernel32.CreateJobObjectW(None, None)
    if not forbids:
        info.BasicLimitInformation.LimitFlags |= 0x800                      # JOB_OBJECT_LIMIT_BREAKAWAY_OK
    assert kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    try:
        assert kernel32.AssignProcessToJobObject(job, int(starter._handle))
        starter.stdin.write("go\n")
        starter.stdin.flush()
        assert starter.stdout.readline().strip() == "plays"
    finally:
        kernel32.CloseHandle(job)                                           # its owner is gone: the job ends the starter
        starter.wait(10)
        starter.stdin.close()
        starter.stdout.close()
    if forbids:
        assert house.all_gone() and "it ends with its starter" in house.log()
        return
    window = house.window()
    assert window.sees(phase="playing") and "it outlives its starter" in house.log()


@pytest.mark.skipif(not WINDOWS, reason="Windows' own word for sleep")
def test_sleep_is_a_pause_and_waking_starts_nothing(house, plays):
    """Windows says it to every top-level window. Control: the window that only hears messages is none of those."""
    import ctypes

    from core.windows.message_window import MessageOnlyWindow

    user32, window = ctypes.WinDLL("user32"), shown_by_windows(plays)
    assert window and user32.IsWindowVisible(ctypes.c_void_p(window)) == 0
    tell_window(window, 0x0218, 0x0004)                                     # WM_POWERBROADCAST, it suspends
    assert plays.sees(playing=False, phase="paused")
    tell_window(window, 0x0218, 0x0012)                                     # it is awake again
    assert plays.ask("volume", volume=0.4)["done"] and plays.sees(volume=0.4) and not plays.state["playing"]
    deaf = MessageOnlyWindow("SRPSS_Deaf", lambda *_heard: None, label="a test")
    assert deaf.open()
    try:
        told: list[int] = []
        each = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(lambda one, _: told.append(one) or True)
        user32.EnumWindows(each, None)                                      # everybody Windows would tell
        assert window in told and deaf.hwnd not in told
    finally:
        deaf.close()


def test_it_sleeps_while_a_song_plays_but_for_the_save_and_while_it_stands(house):
    """Each wake-up of the thread that decides leaves a byte. The save comes every three seconds here instead of sixty."""
    woken = house.folder / "woken"
    house.change("import smp.host.process as process; from PySide6.QtCore import QAbstractEventDispatcher as D; process.SAVE_PLACE_S = 3; "
                 f"begin = process.Music.start; note = open({str(woken)!r}, 'ab', buffering=0); "
                 "process.Music.start = lambda self: (D.instance().awake.connect(lambda: note.write(b'.')), begin(self))[1]")
    window = house.window()
    window.send("open", paths=[house.songs("1", seconds=60)], play=True)
    assert window.sees(phase="playing")
    let_pass(3)
    before = woken.stat().st_size
    let_pass(9.2)
    playing = woken.stat().st_size - before
    window.ask("pause")
    let_pass(5.5)                                                            # the fade, the last save, and the output is let go
    before = woken.stat().st_size
    let_pass(5)
    print(f"woken {playing} times in 9 s of playing with a save every 3 s, {woken.stat().st_size - before} times in 5 s of pause")
    assert 1 <= playing <= 8 and woken.stat().st_size == before


def test_displays_go_and_come_under_a_song_and_the_next_press_works(house, plays):
    """What leases on the app itself keeps the music through a rebuild. Control: on a display's lease it is gone."""
    from core.application_services import APPLICATION_GENERATION, ApplicationServices

    services = ApplicationServices()
    services.register("music", lambda: plays)
    for generation in (APPLICATION_GENERATION, 1):
        services.admit_generation(generation)
    media, card = (services.lease("music", generation=generation) for generation in (APPLICATION_GENERATION, 1))
    services.retire_generation(1)
    services.admit_generation(2)
    assert card.service is None and media.service.ask("next")["done"] and until(lambda: plays.title == "2")
    assert services.lease("music", generation=2).service is plays and plays.state["playing"]


# wishes ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("counts_its_own", (True, False), ids=("as it is", "control: a step only from the song that is now"))
def test_twenty_volumes_and_three_steps_in_one_write_all_arrive(house, counts_its_own):
    if not counts_its_own:
        house.change("import smp.host.playback as playback\nplayback.PlaybackService._is_still = "
                     "lambda self, seen, _hand: seen == self.queue.id_of(self.queue.current)")
    plays = house.window()
    plays.send("open", paths=[house.songs("1", "2", "3")], play=True)
    assert plays.sees(phase="playing")
    house.songs("4", "5")
    plays.ask("add", paths=[str(house.folder / "music" / "4.wav"), str(house.folder / "music" / "5.wav")])
    assert until(lambda: plays.state["queue"]["count"] == 5)
    sent = [plays.send("volume", volume=step / 20) for step in range(20)] + [plays.send("next") for _ in range(3)]
    assert until(lambda: sent[-1] in plays.answers)
    if not counts_its_own:
        assert [plays.answers[n]["done"] for n in sent[-3:]] == [True, False, False]
        return
    assert all(plays.answers[n]["done"] for n in sent) and until(lambda: plays.title == "4") and plays.state["volume"] == 0.95


@pytest.mark.parametrize("anybody", (False, True), ids=("as it is", "control: every step counts"))
def test_of_two_hands_on_one_song_one_steps(house, anybody):
    if anybody:
        house.change("import smp.host.playback as playback; playback.PlaybackService._is_still = lambda *_: True")
    plays, other = house.window(), house.window(PLAYER)
    plays.send("open", paths=[house.songs("1", "2", "3")], play=True)
    assert plays.sees(phase="playing") and until(lambda: other._call()) and other.sees(phase="playing")
    seen = plays.state["song"]["id"]
    first, second = plays.ask("next", seen=seen), other.ask("next", seen=seen)
    if anybody:
        assert second["done"] and until(lambda: plays.title == "3")
        return
    assert first["done"] and not second["done"] and second["reason"]
    assert until(lambda: other.title == "2") and plays.title == "2"
    assert other.ask("next")["done"]                                        # from the song it sees now


def test_every_window_hears_the_same_and_the_screensaver_only_the_basic_set(house, plays):
    saver = house.window(SCREENSAVER)
    assert saver.sees(phase="playing") and "queue" not in saver.state and "path" not in saver.state["song"]
    assert saver.ask("pause")["done"] and plays.sees(playing=False)
    assert not saver.ask("open", paths=["x"], play=True)["done"] and not saver.ask("make_room", now=True)["done"]
    house.close(plays)                                                      # and it does not keep the music
    assert house.all_gone() and until(lambda: saver.presence == "none")


def test_folders_and_files_are_played_and_what_cannot_be_is_told(house):
    folder = house.songs("2", "10", "1")
    (house.folder / "music" / "old.wma").write_bytes(b"")
    window = house.window()
    assert window.ask("open", paths=[folder, str(house.folder / "gone.mp3")], play=False)["done"]
    assert until(lambda: window.told) and window.told[0]["count"] == 2
    songs = window.ask("queue", first=0, most=10)["songs"]
    assert [song["path"].rpartition(".")[0][-2:].strip("\\/") for song in songs] == ["1", "2", "10"]
    assert window.sees(playing=False) and until(lambda: window.state["song"]["length"] == 30)
    assert window.ask("song", song=songs[2]["id"])["done"] and window.sees(playing=True) and window.title == "10"


SLOW = ("import smp.host.files as files, pathlib, time\nfind = files.find\n"
        "def slow(paths, over):\n    while paths[0].endswith('slow') and not pathlib.Path({gate!r}).exists(): time.sleep(0.01)\n"
        "    return find(paths, over)\nfiles.find = slow")


def test_a_picked_song_drops_none_that_are_being_added(house, plays):
    house.close(plays)
    assert house.all_gone()
    gate = house.folder / "gate"
    house.change(SLOW.format(gate=str(gate)))
    window = house.window()
    window.need()
    assert window.sees(phase="paused")
    (house.folder / "slow").mkdir()
    (house.folder / "music" / "3.wav").rename(house.folder / "slow" / "4.wav")
    window.send("add", paths=[str(house.folder / "slow")])
    songs = window.ask("queue", first=0, most=9)["songs"]
    assert window.ask("song", song=songs[1]["id"])["done"] and until(lambda: window.title == "2")
    gate.touch()
    assert until(lambda: window.state["queue"]["count"] == 4) and window.title == "2"


def test_a_folder_that_gives_no_answer_keeps_no_other_from_being_opened(house):
    gate = house.folder / "gate"
    house.change(SLOW.format(gate=str(gate)))
    window = house.window()
    window.ask("open", paths=[str(house.folder / "slow")], play=True)
    assert window.ask("open", paths=[house.songs("1")], play=True)["done"]
    assert window.sees(phase="playing") and window.title == "1" and not window.state["queue"]["reading"]
    gate.touch()                                                            # and when it answers after all, nobody wants it any more
    let_pass(0.3)
    assert window.title == "1" and not window.told


def test_a_wish_that_cannot_be_done_has_an_answer_and_so_has_the_one_behind_it(house, plays):
    house.change("")
    sent = [plays.send("seek", place=1e308), plays.send("volume", volume=0.3)]
    assert until(lambda: all(n in plays.answers for n in sent))
    assert not plays.answers[sent[0]]["done"] and plays.answers[sent[0]]["reason"] and plays.answers[sent[1]]["done"]
    assert plays.sees(phase="playing", volume=0.3)


@pytest.mark.parametrize("plays_on", (False, True), ids=("as it is", "control: the next song is given all the same"))
def test_left_alone_it_ends_with_its_song_and_the_next_start_stands_on_the_one_behind(house, plays_on):
    if plays_on:
        house.change("import smp.host.playback as playback; playback.PlaybackService.end_with_this = lambda self, on: None; "
                     "import smp.host.process as process; process.Music._on_moved = lambda self: None")
    window = house.window()
    window.send("open", paths=[house.songs("1", "2", "3", seconds=4)], play=True)
    assert window.sees(phase="playing")
    house.close(window, failed=True)                                        # killed, without "I close"
    assert house.all_gone(8) is not plays_on
    window = house.window()
    window.need()
    assert until(lambda: window.state) and (window.title != "1" and window.state["playing"] is plays_on)
    assert plays_on or window.title == "2" and "left_alone" not in window.reason


def test_the_engine_goes_through_settings_and_ends_and_the_music_notices_only_the_end(house, monkeypatch, tmp_path, qtbot):
    """The real thing: the kernel's own service, the engine's stop and its new displays, and "I close" when the app ends."""
    from core import product
    from core.application_services import APPLICATION_GENERATION, MUSIC
    from core.network import bounded_dns
    from core.smp import SMP_FLAG
    from engine import engine_handlers, runtime_destruction
    from engine.screensaver_engine import EngineState
    from PySide6.QtCore import QTimer
    from tests.test_application_services import STUB, _drain_until, engine_without_screens
    from ui.settings_dialog import SettingsDialog

    monkeypatch.setattr(product, "current_product", lambda: DASHBOARD)
    monkeypatch.setattr(sys, "argv", [*sys.argv, SMP_FLAG])
    leases: list = []
    engine = engine_without_screens(monkeypatch, tmp_path, events=[], leases=leases, consumers=[])
    monkeypatch.setattr(SettingsDialog, "show", lambda dialog: QTimer.singleShot(0, dialog.reject))
    engine.kernel._start_running_apps()
    engine.kernel._start_application_services()
    services = engine.application_services
    services.register(STUB, lambda: SimpleNamespace(retire=lambda *, failed: None))
    assert engine._initialize_display()
    engine._transition_state(EngineState.RUNNING)
    media, card = (services.lease(MUSIC, generation=one) for one in (APPLICATION_GENERATION, leases[0].generation))
    media.service.send("open", paths=[house.songs("1", "2", "3")], play=True)
    watcher = house.window(SCREENSAVER)
    assert until(lambda: media.service.state and media.service.state["phase"] == "playing") and until(lambda: watcher._call())
    pid, number = media.service.process["process"], media.service.state["number"]
    engine_handlers.on_settings_requested(engine)
    _drain_until(qtbot, lambda: len(leases) == 2 and engine._get_state() is EngineState.RUNNING and not engine._settings_dialog_active)
    assert card.service is None and media.service.state["playing"] and media.service.state["number"] <= number + 2      # the watcher came
    media.service.send("next")
    assert until(lambda: watcher.title == "2" and watcher.state["phase"] == "playing") and watcher.process["process"] == pid
    ended: list = []
    monkeypatch.setattr(bounded_dns, "close_network_admission", lambda: None)
    monkeypatch.setattr(runtime_destruction, "request_application_quit", ended.append)
    engine.thread_manager = SimpleNamespace(shutdown=lambda *_a, **_k: True)
    engine.stop()
    _drain_until(qtbot, lambda: bool(ended))
    assert house.all_gone(5) and until(lambda: watcher.presence == "none") and "the last window was closed" in house.log()


@pytest.mark.parametrize("noted", (True, False), ids=("as it is", "control: nobody has noted which song it was"))
def test_a_song_that_ends_the_process_does_not_lock_the_listener_out(house, noted):
    """Every process dies here when it gives the song "2" or "3" to the core, as a decoder would that crashes over such files."""
    deadly = house.folder / "deadly"
    house.change("import smp.host.playback as playback, os, pathlib\nsend = playback.PlaybackService._send\n"
                 f"deadly = pathlib.Path({str(deadly)!r})\n"
                 "def gives(self, kind, **wish):\n    if str(wish.get('path', '')).endswith(('2.wav', '3.wav')) and deadly.exists(): os._exit(3)\n"
                 "    return send(self, kind, **wish)\nplayback.PlaybackService._send = gives\n"
                 + ("" if noted else "import core.music_link.where as where; where.MusicLock.note = lambda self, **_more: self._say(b'{}')"))
    window = house.window()
    window.ask("open", paths=[house.songs("1", "2", "3")], play=False)
    assert until(lambda: window.state and window.state["song"]) and window.ask("next")["done"]
    assert until(lambda: window.title == "2") and until(lambda: house.kept("place.json").get("entry") == 2)
    assert not noted or until(lambda: house.kept("music.lock").get("opening") == [])
    deadly.touch()
    kill(window)                                                            # and the next one comes up with that song
    assert until(lambda: window.reason) and window.presence == "none" and not house.running()       # which dies before it is there
    window.need()                                                           # its user tries once more
    if not noted:
        assert until(lambda: window.reason) and not house.running() and window.state is None
        return
    assert until(lambda: window.state) and window.title == "2" and "Play tries it" in window.state["trouble"]
    assert not window.state["playing"] and window.state["phase"] == "paused"
    assert window.ask("open", paths=[str(house.folder / "music" / "1.wav")], play=True)["done"] and until(lambda: window.title == "1")
    assert window.sees(phase="playing", trouble="")
    let_pass(0.5)
    assert window.presence == "here" and len(house.running()) == 1


def test_a_note_that_cannot_be_written_stops_no_music(house):
    full = house.folder / "full"
    house.change("import core.music_link.where as where, pathlib\nsay = where.MusicLock._say\n"
                 f"full = pathlib.Path({str(full)!r})\n"
                 "def says(self, text):\n    if full.exists(): raise OSError('the disk is full')\n    say(self, text)\n"
                 "where.MusicLock._say = says")
    window = house.window()
    window.need()
    assert until(lambda: window.state)
    full.touch()
    assert window.ask("open", paths=[house.songs("1", "2")], play=True)["done"] and window.sees(phase="playing")
    assert window.ask("next")["done"] and until(lambda: window.title == "2") and window.sees(phase="playing")
    assert house.log().count("text cannot be written") == 1


def test_what_could_not_be_written_is_written_later_without_anybody_doing_anything(house):
    full = house.folder / "full"
    house.change("import smp.host.kept as kept, smp.host.process as process, pathlib\nprocess.OWES_S = 0.2\n"
                 f"write, full = kept.atomic_write_bytes, pathlib.Path({str(full)!r})\n"
                 "def writes(*what, **how):\n    if full.exists(): raise OSError('the disk is full')\n    write(*what, **how)\n"
                 "kept.atomic_write_bytes = writes")
    window = house.window()
    window.ask("open", paths=[house.songs("1", "2")], play=False)
    assert window.sees(phase="paused") and until(lambda: house.kept("place.json").get("entry") == 1)
    full.touch()
    window.ask("seek", place=9.0)
    assert until(lambda: "disk is full" in window.state["unkept"]) and house.kept("place.json")["place"] < 1
    full.unlink()
    assert window.sees(unkept="") and until(lambda: 8.9 < house.kept("place.json")["place"] < 10)


def test_the_pc_is_kept_awake_while_it_plays_and_no_longer(house):
    """What the process asks of the system, and that the system has heard it: of this thread, for it tells only its own."""
    from smp.host.system import System

    asked = house.folder / "awake"
    house.change("import smp.host.system as system, smp.host.process as process, pathlib\nkeep = system.System.keep_awake\n"
                 f"def note(self, on):\n    with open({str(asked)!r}, 'a') as file: file.write(str(int(on)))\n    keep(self, on)\n"
                 "system.System.keep_awake = note")
    window = house.window()
    window.ask("open", paths=[house.songs("1")], play=False)
    assert window.sees(phase="paused") and not asked.exists()
    window.ask("play")
    assert window.sees(phase="playing") and until(lambda: asked.exists() and asked.read_text() == "1")
    window.ask("pause")
    assert window.sees(phase="paused") and until(lambda: asked.read_text() == "10")
    if not WINDOWS:
        return
    import ctypes

    state = ctypes.WinDLL("kernel32").SetThreadExecutionState
    state.argtypes, state.restype = (ctypes.c_uint32,), ctypes.c_uint32
    system = System(lambda: None, lambda: None)
    try:
        for on in (True, False):
            system.keep_awake(on)
            assert bool(state(0x80000000) & 1) is on                        # it gives back what was asked before
    finally:
        system.close()


@pytest.mark.parametrize("early", (False, True), ids=("as it is", "control: it signs off first"))
def test_when_the_link_says_that_it_went_the_lock_is_free(house, early):
    from core.music_link.where import MusicLock

    if early:
        house.change("import smp.host.process as process, time; close = process.Music.close\n"
                     "process.Music.close = lambda self: (self._link.close(), time.sleep(0.5), close(self))")
    window = house.window()
    window.need()
    assert window.sees(phase="empty") and until(lambda: window._link.is_running(words.ROLE))
    free: list[bool] = []

    def went(role: str) -> None:
        if role == words.ROLE and not watcher.is_running(role):
            lock = MusicLock()
            free.append(lock.take({}))
            lock.release()

    from core.running_apps import RunningApps

    watcher = RunningApps("Watcher")
    assert watcher.start()
    watcher.changed.connect(went)
    try:
        house.close(window)
        assert until(lambda: free) and free == [not early]
    finally:
        watcher.close()


def test_an_app_whose_process_dies_while_it_closes_is_gone_all_the_same(house):
    """Qt's own wait for an answer never returned then (``Connection.say_goodbye``)."""
    for turn in range(12):
        window = house.window()
        window.need()
        assert window.sees(phase="empty")
        process = psutil.Process(window.process["process"])
        killer = threading.Timer(turn * 0.0005, process.kill)
        process.suspend()                                                   # so the answer does not come before its end
        killer.start()
        begun = time.monotonic()
        house.close(window)
        assert time.monotonic() - begun < 0.9
        killer.join()
        assert house.all_gone()


def test_a_song_that_is_gone_is_told_and_the_next_one_plays(house):
    folder = house.songs("1", "2", "3", seconds=3)
    window = house.window()
    window.ask("open", paths=[folder], play=False)
    assert until(lambda: window.state and window.state["song"])
    (house.folder / "music" / "2.wav").unlink()
    assert window.ask("next")["done"]
    assert until(lambda: window.state["trouble"]) and not window.state["playing"] and window.title == "2"     # it stands: nobody plays
    assert window.ask("play")["done"] and until(lambda: window.title == "3" and window.state["phase"] == "playing")
    assert [news["title"] for news in window.told if news["what"] == "failed"][-1] == "2"


def test_songs_are_taken_out_and_moved_and_every_window_hears_it(house, plays):
    ids = [song["id"] for song in plays.ask("queue", first=0, most=9)["songs"]]
    other = house.window(PLAYER)
    assert plays.ask("move", songs=[ids[2]], before=ids[1])["done"] and plays.ask("remove", songs=[ids[0]])["done"]
    assert until(lambda: other.title == "3" and other.state["phase"] == "playing") and other.state["queue"]["count"] == 2
    assert [song["id"] for song in other.ask("queue", first=0, most=9)["songs"]] == [ids[2], ids[1]]
    assert not plays.ask("move", songs=[ids[0]], before="")["done"] and not plays.ask("remove", songs=[1])["done"]
    saver = house.window(SCREENSAVER)
    assert until(lambda: saver.process) and not saver.ask("remove", songs=[ids[1]])["done"]
    house.close(plays)
    house.close(other)
    assert house.all_gone()
    again = house.window()
    again.need()
    assert again.sees(phase="paused") and [song["id"] for song in again.ask("queue", first=0, most=9)["songs"]] == [ids[2], ids[1]]


# the windows among themselves ------------------------------------------------------------------------------------------------
def test_one_window_brings_another_forward_and_everybody_knows_who_shows_the_player(house, plays):
    assert not plays.ask("come_forward", show="player")["done"]             # nobody else is there
    other = house.window(PLAYER, shows=["player"])
    other.asked.connect(lambda ask: other.reply(ask, done=True))
    assert until(lambda: plays.state and any(one["shows"] == ["player"] for one in plays.state["windows"]))
    answer = plays.ask("come_forward", show="player")
    assert answer["done"] and answer["process"] == psutil.Process().pid
    assert not plays.ask("come_forward", show="displays")["done"]
    saver = house.window(SCREENSAVER)
    assert until(lambda: saver.process) and not saver.ask("come_forward", show="player")["done"]
    assert plays.state["shown"] is None and other.ask("player_window", on=True)["done"]
    assert not plays.ask("come_forward", show="displays")["done"]
    assert until(lambda: plays.state["shown"] and plays.state["shown"]["product"] == PLAYER.name)
    house.close(other, failed=True)                                         # as if it were killed
    assert plays.sees(shown=None)


def test_another_window_that_does_not_answer_is_named_and_not_the_player(house):
    house.change("import smp.host.process as process; process.ASK_S = 1.0")
    plays, other = house.window(), house.window(PLAYER, shows=["player"])
    plays.need()
    assert until(lambda: plays.process) and until(lambda: other._call()) and until(
        lambda: plays.state and any(one["shows"] == ["player"] for one in plays.state["windows"]))
    asks: list[dict] = []
    other.asked.connect(asks.append)                                        # heard, and not answered
    n = plays.send("come_forward", show="player")
    assert until(lambda: asks) and plays.ask("volume", volume=0.2)["done"] and n not in plays.answers
    assert until(lambda: n in plays.answers) and plays.answers[n]["reason"] == "The other app does not answer." and plays.reason == ""
    other.reply(asks[0], done=True)                                         # too late, and nobody minds
    assert plays.ask("volume", volume=0.3)["done"]


# who does not behave --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("keeps_all", (False, True), ids=("as it is", "control: every state is kept for it"))
def test_a_window_that_never_reads_holds_up_nobody(house, keeps_all):
    change = "import smp.host.server as server, smp.host.queue as queue; queue.secrets = __import__('secrets')"
    if keeps_all:
        change += "\ndef every(self, window):\n    window.behind = False\n    self.say(window, self._state())\n" \
                  "server.Pipe._catch_up = lambda self, window: every(self, window) if window.behind else None"
    house.change(f"exec({change!r})")
    window = house.window()
    window.need()
    assert window.sees(phase="empty")
    deaf = QLocalSocket()
    deaf.setReadBufferSize(1)
    deaf.connectToServer(pipe_name())
    deaf.write(packed(words.hello(PLAYER.name)))
    assert until(lambda: len(window.state["windows"]) == 2)
    long = "x" * 200_000                                                    # a state is big with such a name of a player
    for step in range(40):
        assert window.ask("choose", player=f"{step}{long}")["done"]
    assert until(lambda: len(window.state["windows"]) == (1 if keeps_all else 2), 5), house.log()[-2000:]
    deaf.abort()


@pytest.mark.parametrize("bytes_", (b"\0\0\0\0", b"\xff\xff\xff\x7f", b"\5\0\0\0hello", packed({"say": "wish", "n": 1, "do": "play"})))
def test_nonsense_ends_that_connection_only(house, plays, bytes_):
    caller = QLocalSocket()
    caller.connectToServer(pipe_name())
    caller.write(bytes_)
    assert until(lambda: caller.state() == QLocalSocket.LocalSocketState.UnconnectedState)
    assert plays.ask("volume", volume=0.3)["done"] and "nonsense" in house.log()


# silence --------------------------------------------------------------------------------------------------------------------
def test_who_is_silent_never_gets_a_module_that_can_open_a_device():
    from core.audio.admission import hushed
    from smp.host.sound import make_engine

    assert hushed(desktop="Default", wish=None) is None
    assert hushed(desktop="Default", wish=False) and hushed(desktop="SRPSS_Tests", wish=None)
    asked = []
    module = SimpleNamespace(Engine=lambda **how: how)
    load = lambda **which: asked.append(which) or SimpleNamespace(module=module)        # noqa: E731
    assert make_engine(True, load)[0] == {"rate": 48000} and asked == [{}]
    heard = make_engine(False, load)[0]
    assert heard["listener"] is heard["alone"] is True and asked[1] == {"name": loader.LISTENER_NAME}
    assert heard["name"] == "SRPSS" and (Path(heard["icon"]).is_file() if WINDOWS else heard["icon"] == "")
    for word in ("off", "Off", "no", ""):                                   # what the app takes for silence, its music does, too
        assert _handed([f"--app-sounds={word}"]).count("--app-sounds=off") == 1
    assert _handed(["--fresh"]) == _handed([]) and "--verbose" in _handed(["--verbose"])


def _handed(said: list[str]) -> list[str]:
    before, sys.argv = sys.argv, ["main.py", *said]
    try:
        return command("Dashboard")
    finally:
        sys.argv = before


#: ``ui`` brings the app's whole pack of pictures with it (audit, 2 January 2027).
NEVER_LOADED = {"ui", "PySide6.QtGui", "PySide6.QtQuick", "PySide6.QtWidgets", "numpy", "core.settings.settings_manager",
                "core.threading", "engine.application_kernel"}


@pytest.mark.parametrize("more", ("", "PySide6.QtGui"), ids=("as it is", "control: it loads something of the screen"))
def test_after_all_its_work_the_running_process_has_nothing_of_the_screen(house, more):
    """Asked of the process itself, when it ends: what is loaded late is found, too."""
    there = house.folder / "modules"
    house.change(f"import atexit, pathlib, sys\natexit.register(lambda: pathlib.Path({str(there)!r}).write_text(' '.join(sys.modules)))\n"
                 + (f"import {more}" if more else ""))
    window = house.window()
    window.send("open", paths=[house.songs("1", "2")], play=True)
    assert window.sees(phase="playing") and window.ask("next")["done"] and window.ask("shuffle", on=True)["done"]
    window.ask("pause")
    assert until((house.library / "queue.json").is_file)
    house.close(window)
    assert house.all_gone()
    loaded = set(there.read_text().split())
    assert NEVER_LOADED & loaded == ({more} if more else set()) and {"smp.host.process", "_srpss_audio_core"} <= loaded


def test_it_loads_nothing_of_the_screen_and_an_app_without_the_gate_nothing_of_it():
    def loaded(code: str) -> set[str]:
        done = subprocess.run([sys.executable, "-c", f"import sys\n{code}\nprint(*sys.modules)", "--smp"], cwd=ROOT, text=True,
                              capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert done.returncode == 0, done.stderr
        return set(done.stdout.split())

    process = loaded("import smp.host.process, smp.host.system; from smp.audio import loader; loader.load()")
    assert not NEVER_LOADED & process and "PySide6.QtNetwork" in process
    client = loaded("import core.music_link.client")
    assert not [name for name in client if name == "smp" or name.startswith(("smp.", "_srpss"))] and not NEVER_LOADED & client
    assert NEVER_LOADED & loaded("import engine.application_kernel")               # what the check looks for has these names
    assert "core.music_link.client" not in loaded("import core.application_services")

