"""What Linux alone has of the player's process: the signal to end, a starter whose whole group is killed, logind's word for sleep
and its lock that keeps the PC awake. The rest runs on both systems (``test_music_process.py`` and its like)."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading

import psutil
import pytest

from tests._music_process import ROOT, house, plays, pytestmark as needs_the_core, until  # noqa: F401

pytestmark = [*(needs_the_core if isinstance(needs_the_core, list) else [needs_the_core]),
              pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")]


@pytest.mark.parametrize("name", ("SIGTERM", "SIGHUP"))                # by name: Windows reads this file, too
def test_the_session_ends_and_it_has_saved(house, plays, name):
    plays.ask("seek", place=8.0)
    os.kill(plays.process["process"], getattr(signal, name))
    assert house.all_gone(5) and 7.9 < house.kept("place.json")["place"] < 15
    assert until(lambda: plays.presence == "none") and plays.reason == "" and "session" in house.log()


def test_control_without_an_ear_for_the_signal_it_dies_and_has_not_saved(house):
    house.change("import signal; signal.signal = lambda *_what: None")
    window = house.window()
    window.send("open", paths=[house.songs("1")], play=True)
    assert window.sees(phase="playing")
    os.kill(window.process["process"], signal.SIGTERM)
    assert until(lambda: window.presence == "starting") and not house.kept("place.json")
    assert until(lambda: window.process)


@pytest.mark.parametrize("of_its_own", (True, False), ids=("as it is", "control: in the group of its starter"))
def test_the_starter_and_its_whole_group_are_killed_and_the_song_goes_on(house, of_its_own):
    """As a terminal does that is closed, or a desktop that kills an app."""
    code = ("import subprocess, sys; sys.path.insert(0, sys.argv.pop(1)); folder = sys.argv.pop(1)\n"
            + ("" if of_its_own else "class Here(subprocess.Popen):\n    def __init__(self, *how, **more):\n"
               "        more.pop('start_new_session', None); super().__init__(*how, **more)\nsubprocess.Popen = Here\n")
            + "from PySide6.QtCore import QCoreApplication\napp = QCoreApplication([])\nfrom core.music_link.client import MusicClient\n"
              "from core.product import DASHBOARD\nfrom core.running_apps import RunningApps\nlink = RunningApps('Starter'); link.start()\n"
              "client = MusicClient(DASHBOARD, link)\nclient.changed.connect(lambda: client.state and client.state['phase'] == 'playing' "
              "and print('plays', flush=True))\nclient.send('open', paths=[folder], play=True)\napp.exec()")
    starter = subprocess.Popen([sys.executable, "-c", code, str(ROOT), house.songs("1"), *sys.argv[1:]], stdout=subprocess.PIPE, text=True,
                               start_new_session=True)
    try:
        assert starter.stdout.readline().strip() == "plays"
    finally:
        os.killpg(starter.pid, signal.SIGKILL)
        starter.wait(10)
        starter.stdout.close()
    if not of_its_own:
        assert house.all_gone(5)
        return
    window = house.window()
    assert window.sees(phase="playing", playing=True)


class Logind:
    """logind, as far as a player knows it, on a bus of the test's own."""

    def __init__(self) -> None:
        from jeepney import DBusAddress, message_bus, new_method_call
        from jeepney.io.blocking import open_dbus_connection

        self._daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"], stdout=subprocess.PIPE, text=True)
        self.address = self._daemon.stdout.readline().strip()
        self._bus = open_dbus_connection(bus=self.address, enable_fds=True)
        self._bus.send_and_get_reply(new_method_call(message_bus, "RequestName", "su", ("org.freedesktop.login1", 0)), timeout=5)
        self._me = DBusAddress("/org/freedesktop/login1", interface="org.freedesktop.login1.Manager")
        self.asked, self.held = [], None
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        from jeepney import HeaderFields, MessageType, new_method_return

        try:
            while True:
                message = self._bus.receive()
                if message.header.message_type is MessageType.method_call and message.header.fields[HeaderFields.member] == "Inhibit":
                    self.held, given = os.pipe()
                    self.asked.append(message.body)
                    self._bus.send(new_method_return(message, "h", (given,)))
                    os.close(given)
        except Exception:
            return                                                           # the daemon is gone

    def lock_is_held(self) -> bool:
        """The reader of a pipe hears of its end when the last writer is closed."""
        import select

        return self.held is not None and not select.select([self.held], [], [], 0)[0]

    def says(self, asleep: bool) -> None:
        from jeepney import new_signal

        self._bus.send(new_signal(self._me, "PrepareForSleep", "b", (asleep,)))

    def end(self) -> None:
        self._daemon.kill()
        self._daemon.wait()
        self._daemon.stdout.close()


@pytest.mark.skipif(shutil.which("dbus-daemon") is None, reason="no D-Bus here")
def test_logind_keeps_the_pc_awake_while_it_plays_and_its_word_for_sleep_is_a_pause(house, monkeypatch):
    logind = Logind()
    try:
        monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", logind.address)
        window = house.window()
        window.ask("open", paths=[house.songs("1")], play=False)
        assert window.sees(phase="paused") and not logind.asked              # at rest it asks for nothing
        window.ask("play")
        assert until(lambda: logind.asked) and logind.asked[0][0] == "idle" and logind.asked[0][3] == "block" and until(logind.lock_is_held)
        logind.says(True)
        assert window.sees(playing=False, phase="paused") and until(lambda: not logind.lock_is_held())
        logind.says(False)                                                   # awake again, and nothing begins by itself
        assert window.ask("volume", volume=0.4)["done"] and window.sees(volume=0.4) and not window.state["playing"]
        window.ask("play")
        assert until(lambda: len(logind.asked) == 2)
    finally:
        logind.end()
    assert window.ask("pause")["done"]                                       # the bus is gone, and the player is not


def test_a_socket_that_a_dead_process_left_is_in_nobodys_way(house, plays):
    from core.music_link.where import pipe_name

    assert until(lambda: house.kept("place.json"))
    process = psutil.Process(plays.process["process"])
    house.close(plays, failed=True)
    process.kill()
    assert house.all_gone(5) and os.path.exists(pipe_name())
    window = house.window()
    window.need()
    assert window.sees(phase="paused") and len(house.running()) == 1
    house.close(window)
    assert house.all_gone() and not os.path.exists(pipe_name())
