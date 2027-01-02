"""Every way from one state of the client to the next (``core/music_link/client.py``, its table), with a process, a link and a
start that do here what the test says. With the real ones: ``test_music_process.py`` and its like."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer

from core.music_link import client as client_module
from core.music_link import words
from core.music_link.client import SILENT, At
from core.music_link.frames import Reader, packed
from core.music_link.where import pipe_name
from core.product import DASHBOARD, SCREENSAVER
from tests._music_process import House, Window, let_pass, until


class Link(QObject):
    changed = Signal(str)
    there = False

    def is_running(self, role: str) -> bool:
        return self.there and role == words.ROLE

    def says(self, there: bool) -> None:
        self.there = there
        self.changed.emit(words.ROLE)


class Start:
    """A process that was started. It has not come to anything yet, and ends when the test says so."""

    made: list[Start]

    def __init__(self, _call, over, _parent) -> None:
        self._over, self.process, self.forgotten = over, SimpleNamespace(pid=1), False
        self.made.append(self)

    def ends(self, code: int) -> None:
        self._over(code)

    def forget(self) -> None:
        self.forgotten = True


class Process:
    """The other end of the pipe."""

    def __init__(self, run: str = "a run") -> None:
        self._server, self._run, self._reader, self.heard = QLocalServer(), run, Reader(), []
        QLocalServer.removeServer(pipe_name())
        assert self._server.listen(pipe_name())
        self._socket = None

    def is_called(self) -> bool:
        if self._socket is None and until(self._server.hasPendingConnections, 5):
            self._socket = self._server.nextPendingConnection()
            self._socket.readyRead.connect(self._read)
            self._read()
        return self._socket is not None and until(lambda: self.heard)

    def _read(self) -> None:
        self.heard += self._reader.feed(self._socket.readAll().data())

    def says(self, **message) -> None:
        self._socket.write(packed(message))

    def hello(self, **other) -> None:
        self.says(**{**words.hello("Dashboard", run=self._run, news=0), **other})

    def wishes(self) -> list[str]:
        return [one["do"] for one in self.heard if one["say"] == "wish"]

    def answers(self, *dos: str) -> None:
        for one in self.heard:
            if one["say"] == "wish" and one["do"] in dos:
                self.says(say="answer", n=one["n"], done=True, reason="")

    def goes(self, **end) -> None:
        """Its last word, or none: it dies."""
        if end:
            self.says(say="end", **end)
            self._socket.flush()
        self._server.close()
        self._socket.disconnectFromServer() if end else self._socket.abort()


@pytest.fixture
def house(qt_app, tmp_path, monkeypatch):
    house = House(tmp_path, monkeypatch)
    Start.made = []
    monkeypatch.setattr(client_module, "Started", Start)
    monkeypatch.setattr(client_module, "end_process", lambda pid: house.ended.append(pid) or True)
    house.ended, house.clients = [], []
    yield house
    for client in house.clients:
        if client._at is not At.OVER:
            client.retire(failed=True)
    house.tidy()


def _client(house, product=DASHBOARD) -> tuple[Window, Link]:
    link = Link()
    client = Window(product, link)
    house.clients.append(client)
    return client, link


def _met(house, product=DASHBOARD, **hello) -> tuple[Window, Link, Process]:
    process = Process()
    client, link = _client(house, product)
    assert client._at is At.CALLED and process.is_called()
    link.there = True
    process.hello(**hello)
    assert until(lambda: client._at is At.MET)
    return client, link, process


# from nobody ----------------------------------------------------------------------------------------------------------------
def test_away_nobody_is_there_and_a_look_starts_nothing(house):
    client, _link = _client(house)
    assert (client._at, client.presence, client.reason, Start.made) == (At.AWAY, "none", "", [])
    assert not client.ask("pause")["done"] and not Start.made                # a pause is none of the wishes that need a process


@pytest.mark.parametrize("by_wish", (False, True))
def test_away_somebody_needs_it_and_it_is_started(house, by_wish):
    client, _link = _client(house)
    client.send("open", paths=["x"], play=True) if by_wish else client.need()
    assert client._at is At.STARTING and client.presence == "starting" and len(Start.made) == 1
    client.need()
    assert len(Start.made) == 1


def test_away_an_app_that_may_not_start_it_is_told_so(house):
    client, _link = _client(house, SCREENSAVER)
    client.need()
    assert client._at is At.AWAY and client.reason and not Start.made and not client.ask("play")["done"]


def test_away_the_link_says_that_it_came(house):
    client, link = _client(house)
    process = Process()
    link.says(True)
    assert client._at is At.CALLED and process.is_called() and client.presence == "none"
    process.hello()
    assert until(lambda: client._at is At.MET) and client.presence == "here"


def test_away_one_is_there_that_cannot_be_reached(house):
    client, link = _client(house)
    link.there = True                                                        # it is going, and has the lock still
    client.need()
    assert client._at is At.WAITING and client.presence == "starting" and not Start.made
    link.says(False)
    assert client._at is At.STARTING and len(Start.made) == 1


# called ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("hello", "presence"), (
    ({}, "here"), ({"session": "another"}, "elsewhere"), ({"full": words.FULL + 1}, "newer"), ({"full": words.FULL - 1}, "older")))
def test_called_its_hello_says_what_it_is(house, hello, presence):
    client, _link, process = _met(house, **hello)
    assert client.presence == presence and client.process["product"] == "Dashboard"
    assert until(lambda: process.wishes() == (["make_room"] if presence == "older" else []))


@pytest.mark.parametrize("waits", (False, True))
def test_called_and_lost_before_its_hello(house, waits):
    process = Process()
    client, link = _client(house)
    assert process.is_called()
    n = client.send("pause")                                                 # held, and it goes to nobody any more
    if waits:
        client.need()
    process.goes()
    assert until(lambda: client._at is not At.CALLED)
    assert client._at is (At.STARTING if waits else At.AWAY) and len(Start.made) == waits
    assert waits or until(lambda: n in client.answers) and not client.answers[n]["done"]


def test_called_and_lost_before_its_hello_again_and_again_it_is_given_up(house):
    """One that dies as soon as it listens was started again without an end."""
    client, _link = _client(house)
    n = client.send("open", paths=["x"], play=True)
    for _ in range(client_module.UNMET_MOST + 1):
        assert client._at is At.STARTING
        process = Process()
        client._on_link(words.ROLE) if client._call() is False else None
        assert client._at is At.CALLED and process.is_called()
        process.goes()
        assert until(lambda: client._at is not At.CALLED)
        Start.made[-1].ends(3)
    assert client._at is At.AWAY and client.reason == words.BROKEN and len(Start.made) == client_module.UNMET_MOST + 1
    assert until(lambda: n in client.answers) and client.answers[n]["reason"] == words.BROKEN


def test_called_and_it_speaks_another_language(house):
    process = Process()
    client, _link = _client(house)
    assert process.is_called()
    process.says(say="how do you do")
    assert until(lambda: client._at is At.AWAY) and client.reason and not Start.made


# met ------------------------------------------------------------------------------------------------------------------------
def test_met_it_ends_for_its_own_reasons(house):
    client, link, process = _met(house)
    n = client.send("volume", volume=0.5)
    process.goes(why="last_window", played=False)
    assert until(lambda: client._at is At.AWAY) and client.reason == "" and client.state is None and client.process is None
    assert not client.answers[n]["done"] and not Start.made


@pytest.mark.parametrize("played", (True, False))
def test_met_it_makes_room_for_ours_which_begins_with_the_press_and_the_wishes_that_waited(house, played):
    client, link, process = _met(house, full=words.FULL - 1)
    volume, repeat = client.send("volume", volume=0.5), client.send("repeat", repeat="all")
    assert until(lambda: process.wishes() == ["make_room", "volume", "make_room"])
    assert [one["now"] for one in process.heard if one.get("do") == "make_room"] == [False, True]
    process.answers("volume", "make_room")
    assert until(lambda: volume in client.answers) and repeat not in client.answers       # the other's number is its own
    process.goes(why="room", played=played)
    assert until(lambda: client._at is At.WAITING) and not Start.made        # it has the lock until the link says that it went
    link.says(False)
    assert client._at is At.STARTING
    new = Process("another run")
    link.says(True)
    assert new.is_called()
    new.hello()
    assert until(lambda: client._at is At.MET and len(new.wishes()) == 1 + played) and new.wishes() == ["repeat", "play"][:1 + played]
    new.answers("repeat")
    assert until(lambda: repeat in client.answers) and client.answers[repeat]["done"]


def test_met_an_older_one_whatever_is_wished_before_its_hello_the_numbers_rise(house):
    process = Process()
    client, _link = _client(house)
    assert process.is_called()
    wishes = [client.send("play"), client.send("volume", volume=0.5), client.send("add", paths=["x"])]
    process.hello(full=words.FULL - 1)
    assert until(lambda: len(process.wishes()) == 3) and process.wishes() == ["play", "volume", "make_room"]
    numbers = [one["n"] for one in process.heard if one["say"] == "wish"]
    assert numbers == sorted(set(numbers)) and process.heard[-1]["now"] is True and wishes == [1, 2, 3]


def test_met_it_makes_room_for_another_app_and_this_one_leaves_it_the_time(house, monkeypatch):
    monkeypatch.setattr(client_module, "ROOM_S", 0.3)
    for somebody in ("comes", "does not", "does not, and a wish waits"):
        client, link, process = _met(house)
        Start.made.clear()
        process.goes(why="room", played=True)
        assert until(lambda: client._at is At.ROOM) and client.presence == "starting"
        link.says(False)
        assert client._at is At.ROOM and not Start.made
        if somebody == "comes":
            new = Process("another run")
            link.says(True)
            assert client._at is At.CALLED and new.is_called()
            new.goes()
        elif somebody == "does not":
            assert until(lambda: client._at is At.AWAY) and not Start.made
        else:
            client.send("play")
            assert client._at is At.ROOM and until(lambda: client._at is At.STARTING)
        client.retire(failed=True)


def test_met_it_dies_and_is_started_once_and_not_twice(house):
    client, link, process = _met(house)
    process.goes()
    link.there = False
    assert until(lambda: client._at is At.STARTING) and len(Start.made) == 1
    new = Process("another run")
    link.says(True)
    assert new.is_called()
    new.hello()
    assert until(lambda: client._at is At.MET)
    new.goes()
    assert until(lambda: client._at is At.AWAY) and "twice" in client.reason and len(Start.made) == 1
    client.need()
    assert client._at is not At.AWAY                                         # its user may wish it all the same


def test_met_it_dies_under_an_app_that_may_not_start_it(house):
    client, _link, process = _met(house, SCREENSAVER)
    process.goes()
    assert until(lambda: client._at is At.AWAY) and not Start.made


def test_met_the_new_one_was_heard_of_before_the_old_one_was_known_to_be_dead(house):
    """Linux hands out what is ready in an order of its own."""
    client, link, process = _met(house)
    process._server.close()
    new = Process("another run")
    link.says(True)
    assert client._at is At.MET
    process._socket.abort()
    assert until(lambda: client._at is At.CALLED) and new.is_called() and not Start.made


# starting -------------------------------------------------------------------------------------------------------------------
def test_starting_another_one_has_the_lock(house, monkeypatch):
    client, link = _client(house)
    client.need()
    link.says(True)                                                          # it is there, and its pipe is not yet
    assert client._at is At.STARTING
    Start.made[0].ends(words.TAKEN)
    assert client._at is At.WAITING and len(Start.made) == 1
    process = Process()
    link.says(True)
    assert client._at is At.CALLED and process.is_called()


def test_starting_the_one_that_had_the_lock_went_just_before(house, monkeypatch):
    """The link has said so while ours still tried, and says it once. A lock that nobody has written his name to is waited for."""
    client, link = _client(house)
    client.need()
    link.says(False)
    Start.made[0].ends(words.TAKEN)
    assert client._at is At.STARTING and len(Start.made) == 2
    Start.made[1].ends(words.TAKEN)
    assert client._at is At.WAITING and len(Start.made) == 2
    client._at, client._taken = At.STARTING, False
    monkeypatch.setattr(client_module, "holder", lambda: {"process": 7})
    Start.made[1].ends(words.TAKEN)
    assert client._at is At.WAITING and len(Start.made) == 2


def test_starting_this_app_was_held_up_and_the_process_went_because_nobody_came(house):
    client, _link = _client(house)
    n = client.send("open", paths=["x"], play=True)
    Start.made[0].ends(0)
    assert client._at is At.STARTING and len(Start.made) == 2 and n not in client.answers


@pytest.mark.parametrize("code", (words.NO_CORE, words.NO_PIPE, 1))
def test_starting_it_cannot_run_and_everybody_who_waits_is_told_why(house, code):
    client, _link = _client(house)
    n = client.send("open", paths=["x"], play=True)
    Start.made[0].ends(code)
    assert client._at is At.AWAY and client.reason == words.EXITS.get(code, words.BROKEN)
    assert until(lambda: n in client.answers) and client.answers[n]["reason"] == client.reason


def test_waiting_for_the_end_of_our_own_last_one(house):
    client, link = _client(house)
    client.need()
    process = Process()
    link.says(True)
    assert process.is_called()
    process.hello()
    assert until(lambda: client._at is At.MET)
    process.goes()
    link.there = False
    assert until(lambda: client._at is At.WAITING) and len(Start.made) == 1  # ours, and the system has not said yet that it ended
    Start.made[0].ends(1)
    assert client._at is At.STARTING and len(Start.made) == 2


@pytest.mark.parametrize("there", (False, True), ids=("as it is", "somebody has the lock whose name is not there"))
def test_waiting_for_another_apps_process_that_died_before_it_was_there(house, monkeypatch, there):
    """Nobody tells of it: the wish stayed without an answer for good."""
    monkeypatch.setattr(client_module, "START_S", 0.2)
    client, _link = _client(house)
    client.send("open", paths=["x"], play=True)
    monkeypatch.setattr(client_module, "holder", lambda: {"process": 7})
    Start.made[0].ends(words.TAKEN)
    assert client._at is At.WAITING
    monkeypatch.setattr(client_module, "holder", lambda: None)
    assert until(lambda: len(Start.made) == 2) and client._at is At.STARTING
    if there:                                                                # it is asked once more, and not for ever
        Start.made[1].ends(words.TAKEN)
        assert client._at is At.WAITING and until(lambda: client.reason == SILENT) and len(Start.made) == 2


# who says nothing -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("at", (At.CALLED, At.STARTING, At.WAITING, At.MET))
def test_whoever_says_nothing_does_not_answer_and_a_word_takes_it_back(house, monkeypatch, at):
    monkeypatch.setattr(client_module, "ANSWER_S", 0.2)
    monkeypatch.setattr(client_module, "START_S", 0.3)
    if at is At.MET:
        client, link, process = _met(house)
        let_pass(0.4)
        assert client.reason == ""                                           # nothing was asked
        client.send("volume", volume=0.5)
    else:
        process = Process() if at is At.CALLED else None
        client, link = _client(house)
        link.there = at is At.WAITING
        client.need()
    assert client._at is at and until(lambda: client.reason) and client.reason == SILENT and client._at is at
    assert process is None or process.is_called()
    if at is At.MET:
        process.says(say="news", number=1, what="ended", song="", title="")
        assert until(lambda: client.told) and client.reason == SILENT        # a word, and the answer is still owed
        process.answers("volume")
    elif at is At.CALLED:
        process.hello()
    else:
        process = Process()
        link.says(True)
    assert until(lambda: client.reason == "") and client._at in (At.MET, At.CALLED)


def test_a_second_wish_that_hangs_behind_an_answered_one_is_noticed(house, monkeypatch):
    monkeypatch.setattr(client_module, "ANSWER_S", 0.3)
    client, _link, process = _met(house)
    client.send("volume", volume=0.5)
    client.send("mute", on=True)
    assert until(lambda: len(process.wishes()) == 2)
    process.answers("volume")
    assert until(lambda: client.answers) and client.reason == "" and until(lambda: client.reason == SILENT)


def test_a_window_that_takes_its_time_to_come_forward_is_not_blamed_on_the_player(house, monkeypatch):
    monkeypatch.setattr(client_module, "ANSWER_S", 0.2)
    client, _link, process = _met(house)
    n = client.send("come_forward", show="player")
    let_pass(0.5)
    assert client.reason == "" and n not in client.answers
    process.answers("come_forward")
    assert until(lambda: n in client.answers) and client.answers[n]["done"]


@pytest.mark.parametrize("found", ("connected", "by the lock", "ours", "nobody"))
def test_restart_ends_the_one_it_is_about_and_starts_another(house, monkeypatch, found):
    monkeypatch.setattr(client_module, "holder", lambda: {"process": 7} if found == "by the lock" else None)
    if found == "connected":
        client, link, process = _met(house, process=5)
        process._server.close()
        link.there = False
    else:
        client, link = _client(house)
        if found == "ours":
            client.need()
    client.restart()
    assert house.ended == {"connected": [5], "by the lock": [7], "ours": [1], "nobody": []}[found]
    if found == "ours":
        assert client._at is At.WAITING
        Start.made[0].ends(1)
    assert client._at is At.STARTING and client.reason == ""


# over -----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("how", ("it answers", "it says nothing", "it dies", "the app has failed"))
def test_over_it_says_that_it_closes_and_waits_a_moment_for_the_answer(house, monkeypatch, how):
    monkeypatch.setattr(client_module, "CLOSE_S", 0.5)
    client, link, process = _met(house)
    take = process._read

    def heard() -> None:
        take()
        if "close" in process.wishes():
            process.answers("close") if how == "it answers" else process._socket.abort() if how == "it dies" else None

    process._socket.readyRead.disconnect()
    process._socket.readyRead.connect(heard)
    begun = time.monotonic()
    client.retire(failed=how == "the app has failed")
    took = time.monotonic() - begun
    assert (took >= 0.45) is (how == "it says nothing") and took < 2
    let_pass(0.05)
    assert process.wishes() == ([] if how == "the app has failed" else ["close"])
    link.there = True
    link.changed.emit(words.ROLE)
    client.need()
    assert client._at is At.OVER and not client.ask("play")["done"] and not Start.made


def test_over_the_process_it_has_started_stays(house):
    client, _link = _client(house)
    client.need()
    client.retire(failed=False)
    assert Start.made[0].forgotten and not house.ended
