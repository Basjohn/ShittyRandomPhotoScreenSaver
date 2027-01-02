"""The process that holds the player's music, as its windows know it (``Music_Process.md``, 8 A). Every process here is a real one,
plays into memory and works in a folder of the test's own; the fixture ends what is left and fails for it."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from types import SimpleNamespace

import psutil
import pytest
from PySide6.QtNetwork import QLocalSocket

from core.music_link import words
from core.music_link.frames import Reader, packed
from core.music_link.start import Started, command
from core.music_link.where import pipe_name
from core.product import DASHBOARD, PLAYER, SCREENSAVER
from smp.audio import loader
from tests._music_process import ROOT, House, let_pass, until

pytestmark = pytest.mark.skipif(not (ROOT / loader.FOLDERS[loader.MODULE_NAME]).is_dir(), reason="this checkout has no audio core")
WINDOWS = sys.platform == "win32"


@pytest.fixture
def house(qt_app, tmp_path, monkeypatch):
    house = House(tmp_path, monkeypatch)
    yield house
    left = house.tidy()
    assert not left, f"these had to be killed: {left}\n{house.log()[-3000:]}"


@pytest.fixture
def plays(house):
    """A window of the Dashboard, and three songs of which the first plays."""
    window = house.window()
    window.send("open", paths=[house.songs("1", "2", "3")], play=True)
    assert window.sees(phase="playing", playing=True) and window.title == "1"
    return window


def _kill(window) -> int:
    import psutil

    process = psutil.Process(window.process["process"])
    process.kill()
    process.wait(10)
    return process.pid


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
        assert until(lambda: window.process is not None or window._try())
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


def test_a_window_that_comes_during_the_end_takes_it_back(house, plays):
    """The fade is made long here, so that the window surely comes in the middle of it."""
    plays.ask("pause")
    house.close(plays)
    assert house.all_gone()
    house.change("import smp.host.process as process, smp.host.playback as playback; process.FADE_MOST_S = 8; "
                 "playback.PlaybackService.rests = False")
    plays = house.window()
    plays.send("play")
    assert plays.sees(phase="playing")
    pid = plays.process["process"]
    other = house.window(PLAYER)
    assert until(lambda: other.process)
    house.close(plays)
    house.close(other)
    late = house.window()
    assert late.sees(playing=True, phase="playing") and late.process["process"] == pid and "taken back" in house.log()
    for process in house.running():                                         # its own end would wait for the long fade
        process.kill()


def test_nobody_comes_and_it_ends_by_itself(house):
    house.change("import smp.host.process as process; process.ALONE_AT_START_S = 1")
    import core.music_link.client as client

    ended: list[int] = []
    started = Started(client.command("Dashboard"), ended.append)
    saver = None
    assert until(lambda: ended or house.running(), 10)
    assert until(lambda: ended, 15) and ended == [0], house.log()
    del started, saver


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
            "client.changed.connect(lambda: client._try() if client.process is None else client.state and "
            "client.state['phase'] == 'playing' and print('plays', flush=True))\n"
            "from PySide6.QtCore import QTimer\nlook = QTimer(interval=50)\nlook.timeout.connect(lambda: client._socket or client._try())\n"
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


@pytest.mark.skipif(not WINDOWS, reason="Windows' own request")
def test_windows_asks_it_to_close_and_it_has_saved(house, plays):
    """As an installer and a sign-out do."""
    pid = plays.process["process"]
    plays.ask("seek", place=7.0)
    done = subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    assert done.returncode == 0 and house.all_gone(5)
    assert until(lambda: plays.presence == "none") and plays.reason == ""   # it has said "I end": nobody starts it again
    assert 6.9 < json.loads((house.library / "place.json").read_text())["place"] < 15


@pytest.mark.skipif(not WINDOWS, reason="Windows' own word for sleep")
def test_sleep_is_a_pause_and_waking_starts_nothing(house, plays):
    """Windows says it to every top-level window. Control: the window that only hears messages is none of those."""
    import ctypes

    from core.windows.message_window import MessageOnlyWindow

    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype, user32.FindWindowW.argtypes = ctypes.c_void_p, (ctypes.c_wchar_p, ctypes.c_wchar_p)
    user32.SendMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    window = user32.FindWindowW(f"SRPSS_Music_{plays.process['process']}_1", None)
    assert window and user32.IsWindowVisible(ctypes.c_void_p(window)) == 0
    user32.SendMessageW(window, 0x0218, 0x0004, 0)                          # WM_POWERBROADCAST, it suspends
    assert plays.sees(playing=False, phase="paused")
    user32.SendMessageW(window, 0x0218, 0x0012, 0)                          # it is awake again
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


def test_killed_it_is_started_once_more_and_a_second_time_not(house, plays):
    run = plays.process["run"]
    plays.ask("seek", place=9.0)
    plays.ask("pause")
    assert until(lambda: (house.library / "place.json").is_file() and '"place":9.' in (house.library / "place.json").read_text())
    number = plays.state["number"]
    (house.library / ".queue.json.abc.tmp").write_text('{"form":1,"na')      # a write that was cut off
    _kill(plays)
    assert until(lambda: plays.process is not None and plays.process["run"] != run and plays.state)
    assert plays.sees(phase="paused") and plays.title == "1" and 8.9 < plays.state["place"]["at"] < 9.5
    assert plays.state["number"] < number + 5 and not list(house.library.glob("*.tmp"))
    _kill(plays)
    assert until(lambda: plays.presence == "none" and "twice" in plays.reason) and house.all_gone(3)


# wishes ---------------------------------------------------------------------------------------------------------------------
def test_twenty_volumes_and_three_steps_in_one_write_all_arrive(house, plays):
    house.songs("4", "5")
    plays.ask("add", paths=[str(house.folder / "music" / "4.wav"), str(house.folder / "music" / "5.wav")])
    assert until(lambda: plays.state["queue"]["count"] == 5)
    sent = [plays.send("volume", volume=step / 20) for step in range(20)] + [plays.send("next") for _ in range(3)]
    assert until(lambda: sent[-1] in plays.answers)
    assert all(plays.answers[n]["done"] for n in sent) and until(lambda: plays.title == "4") and plays.state["volume"] == 0.95


def test_of_two_hands_on_one_song_one_steps(house, plays):
    other = house.window(PLAYER)
    assert other.sees(phase="playing")
    seen = plays.state["song"]["id"]
    first, second = plays.ask("next", seen=seen), other.ask("next", seen=seen)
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


# versions -------------------------------------------------------------------------------------------------------------------
NEWER = "import core.music_link.words as words; words.FULL = 2"


@pytest.mark.parametrize("playing", (True, False))
def test_a_newer_app_takes_over_and_the_song_goes_on_if_it_played(house, monkeypatch, plays, playing):
    """The process is older. It makes room at the next song, the newer one begins with that, by the press the old one had."""
    old = plays.process["process"]
    if not playing:
        plays.ask("pause")
    house.change(NEWER)
    with monkeypatch.context() as patch:
        patch.setattr(words, "FULL", 2)
        newer = house.window(PLAYER)
    if playing:
        assert until(lambda: newer.presence == "older") and newer.sees(phase="playing")
        assert newer.ask("next")["done"]
    assert until(lambda: newer.process is not None and newer.process["process"] != old and newer.presence == "here")
    assert newer.sees(playing=playing) and until(lambda: newer.title == ("2" if playing else "1"))
    assert len(house.running()) == 1
    assert until(lambda: plays.presence == "newer") and plays.process["process"] == newer.process["process"]


def test_an_older_app_steers_a_newer_process_and_is_told_what_it_cannot(house):
    house.change(NEWER)
    window = house.window()
    window.need()
    assert until(lambda: window.presence == "newer") and window.ask("volume", volume=0.5)["done"]
    answer = window.ask("repeat", repeat="all")
    assert not answer["done"] and "update" in answer["reason"] and window.sees(volume=0.5) and "queue" not in window.state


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
    assert until(lambda: plays.state["shown"] and plays.state["shown"]["product"] == PLAYER.name)
    house.close(other, failed=True)                                         # as if it were killed
    assert plays.sees(shown=None)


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
    from smp.host.sound import make_engine, silence

    assert silence(desktop="Default", wish=None) is None
    assert silence(desktop="Default", wish=False) and silence(desktop="SRPSS_Tests", wish=None)
    asked = []
    module = SimpleNamespace(Engine=lambda **how: how)
    load = lambda **which: asked.append(which) or SimpleNamespace(module=module)        # noqa: E731
    assert make_engine(True, load)[0] == {"rate": 48000} and asked == [{}]
    assert make_engine(False, load)[0] .keys() == {"listener"} and asked[1] == {"name": loader.LISTENER_NAME}
    assert "--app-sounds=off" in _handed(["--app-sounds=off"]) and "--fresh" not in _handed(["--fresh"])


def _handed(said: list[str]) -> list[str]:
    before, sys.argv = sys.argv, ["main.py", *said]
    try:
        return command("Dashboard")
    finally:
        sys.argv = before


def test_it_loads_nothing_of_the_screen_and_an_app_without_the_gate_nothing_of_it():
    def loaded(code: str) -> set[str]:
        done = subprocess.run([sys.executable, "-c", f"import sys\n{code}\nprint(*sys.modules)", "--smp"], cwd=ROOT, text=True,
                              capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert done.returncode == 0, done.stderr
        return set(done.stdout.split())

    never = {"PySide6.QtGui", "PySide6.QtQuick", "PySide6.QtWidgets", "numpy", "core.settings.settings_manager", "core.threading",
             "engine.application_kernel"}
    process = loaded("import smp.host.process, smp.host.system; from smp.audio import loader; loader.load()")
    assert not never & process and "PySide6.QtNetwork" in process
    client = loaded("import core.music_link.client")
    assert not [name for name in client if name == "smp" or name.startswith(("smp.", "_srpss"))] and not never & client
    assert never & loaded("import engine.application_kernel")               # what the check looks for has these names
    assert "core.music_link.client" not in loaded("import core.application_services")
    plain = Reader().feed(packed({"say": "x"}))
    assert plain == [{"say": "x"}]
