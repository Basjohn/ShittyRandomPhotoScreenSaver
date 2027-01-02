"""The one client an app has: its connection to the music's process, and what it last heard. A service of the app's kernel
(``core.application_services``), leased by whatever shows or steers the music, so it outlives the displays. It has no queue, no
playing state and no library of its own.

    client.changed.connect(show)             # client.state, client.presence, client.reason
    n = client.send("volume", volume=0.5)    # client.answered(n, answer) follows, always
    client.need()                            # this page needs the process: start it, if this app may

A face never waits for an answer: it shows the wish at once, and takes it back with the reason if it is refused.

**Nobody asks on a timer.** It tries the pipe once when it begins, and then whenever the link between our apps says that the
music came or went. The one timer is a single shot for an answer that does not come. GUI thread only.
"""
from __future__ import annotations

import os
import time
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket

from core.logging.logger import get_logger
from core.music_link import words
from core.music_link.frames import Nonsense, Reader, packed
from core.music_link.start import WINDOWS, Started, command, end_process
from core.music_link.where import holder, pipe_name
from core.product import Product
from core.running_apps import RunningApps, pipe_answers

logger = get_logger(__name__)

#: So long an answer may take before a face says that the player does not answer.
ANSWER_S = 5.0
#: And so long a start may take, on a slow disk with a cold cache: its own, or that of another app's.
START_S = 15.0
#: The app waits so long for the answer to its "I close".
CLOSE_S = 1.0
#: After a second death within this time the process stays down.
DEATHS_S = 60.0
#: An older window leaves the newer one this long to start its own process.
ROOM_S = 10.0

NONE, STARTING, HERE, ELSEWHERE, OLDER, NEWER = "none", "starting", "here", "elsewhere", "older", "newer"
SILENT, NOBODY = "The player does not answer.", "The player is not running."


class MusicClient(QObject):
    #: The state, the presence or its reason is another one.
    changed = Signal()
    #: What became of a wish: its number, and the answer (``done``, ``reason``, and what was asked for).
    answered = Signal(int, dict)
    #: What must not be lost (``words``, ``news``).
    news = Signal(dict)
    #: Another window wishes that this one shows something: the wish. ``reply`` answers it, and it has to be answered.
    asked = Signal(dict)

    def __init__(self, product: Product, link: RunningApps | None, *, shows: Sequence[str] = (),
                 parent: QObject | None = None) -> None:
        """``shows``: what this app can bring to the screen (``words.SHOWS``). ``link``: what the app's kernel knows of our
        other apps. Without it nobody tells when to try again."""
        super().__init__(parent)
        self._product, self._link, self._shows, self._full = product, link, list(shows), words.FULL
        self.state: dict[str, Any] | None = None
        #: The process as it has introduced itself. None: there is no connection.
        self.process: dict[str, Any] | None = None
        self.presence, self.reason = NONE, ""
        self._socket: QLocalSocket | None = None
        self._reader = Reader()
        self._number = 0
        self._held: list[dict[str, Any]] = []                # wishes for a process that is still to come
        self._open: dict[int, float] = {}                    # wishes without an answer, and when they went
        self._waits_since: float | None = None               # a process that holds the lock, or the pipe, and says nothing
        self._started: Started | None = None
        self._way_is_free = False                            # the old process went while the one that was started still tried
        self._wanted = False                                 # somebody waits for a process
        self._run, self._news, self._met = "", 0, 0          # of the last process there was a connection to
        self._ended: dict[str, Any] | None = None            # its "I end"
        self._asked_room = False
        self._goes_on = False                                # it played when it made room: so does the next one
        self._died = -DEATHS_S
        self._over = False
        self._watch = self._timer(self._on_watch)
        self._room = self._timer(self._on_room_over)
        if link is not None:
            link.changed.connect(self._on_link)
        self._try()

    def _timer(self, call) -> QTimer:
        timer = QTimer(self, singleShot=True)
        timer.timeout.connect(call)
        return timer

    # what a face does -------------------------------------------------------------------------------------------------------
    def need(self) -> None:
        """Something is asked of the process that only it has: start it if it is not there, and if this app may."""
        self._wanted = True
        if self._socket is None and not self._room.isActive() and not self._try():
            self._start()

    def send(self, do: str, **values: Any) -> int:
        """A wish. Its number, under which ``answered`` tells what became of it."""
        self._number += 1
        wish, kind = {"say": "wish", "n": self._number, "do": do, **values}, words.WISHES[do]
        if kind.seen and "seen" not in wish:
            song = self.state and self.state["song"]
            if not song:
                return self._refuse(wish, "There is nothing to play.")
            wish["seen"] = song["id"]
        if "paths" in wish:
            wish["paths"] = [os.path.abspath(path) for path in wish["paths"]]       # its folder is another one
        ready = self.process is not None and self._ended is None
        if ready and (kind.basic or self.process["full"] == self._full):
            self._write(wish)
        elif ready and self.presence == NEWER:
            return self._refuse(wish, f"{self._product.name} is older than the player and needs an update for this.")
        elif ready and not self._product.starts_the_music:
            return self._refuse(wish, "Only the Dashboard and the player can do this.")
        elif self._socket is not None and self._ended is None and not ready:        # it has not said hello yet, and will at once
            self._held.append(wish)
        elif kind.starts or ready or self._held:
            self._held.append(wish)
            if ready:                                         # an older process does not know this wish: now, not after the song
                self._ask_for_room(now=True)
            self.need()
        else:
            return self._refuse(wish, NOBODY)
        return self._number

    def reply(self, ask: dict[str, Any], *, done: bool, reason: str = "") -> None:
        """To ``asked``: whether this window has shown it, and why not."""
        if self._socket is not None:
            self._socket.write(packed({"say": "answer", "n": ask["n"], "done": done, "reason": reason}))

    def restart(self) -> None:
        """Its user has said so: the process that does not answer is ended and another one started, paused at its place. It is
        the one that is connected, or the one that has the lock, or one of ours that has come to neither."""
        who = self.process or holder()
        pid = who["process"] if who else self._started.process.pid if self._started else None
        if pid is not None and not end_process(pid):
            return self._tell(self.presence, "The player that does not answer could not be ended.")
        self._died = -DEATHS_S
        self._drop()
        self._tell(NONE)
        self.need()

    # the process is found, or started ---------------------------------------------------------------------------------------
    def _try(self) -> bool:
        """Once. Whether somebody is there."""
        if self._socket is not None:
            return True
        try:
            name = pipe_name()
        except (OSError, RuntimeError) as exc:
            logger.warning("[MUSIC_LINK] the music cannot be looked for: %s", exc)
            return False
        if WINDOWS and not pipe_answers(name):
            return False
        socket = QLocalSocket(self)
        socket.connectToServer(name)
        if socket.state() != QLocalSocket.LocalSocketState.ConnectedState:
            socket.deleteLater()
            return False
        self._socket, self._reader, self._ended, self._asked_room = socket, Reader(), None, False
        self._room.stop()
        socket.readyRead.connect(self._on_bytes)
        socket.disconnected.connect(self._on_lost)
        socket.write(packed(words.hello(self._product.name, full=self._full, shows=self._shows, heard=[self._run, self._news])))
        self._wait_from_now(ANSWER_S)
        return True

    def _start(self) -> None:
        if self._over:
            return
        if not self._product.starts_the_music:
            return self._give_up(NOBODY)
        self._way_is_free = self._started is not None
        if self._way_is_free:                                 # once that one has ended
            return
        try:
            self._started = Started(command(self._product.name), self._on_exit, self)
        except OSError as exc:
            logger.warning("[MUSIC_LINK] the music's process could not be started: %s", exc)
            return self._give_up(words.BROKEN)
        self._tell(STARTING)
        self._wait_from_now(START_S)

    def _on_exit(self, code: int) -> None:
        pid, self._started = self._started.process.pid, None
        if self._over or self._socket is not None or not self._wanted:
            return
        if self._way_is_free or pid == self._met:             # it was the old one
            self._start()
        elif code == words.TAKEN:                             # another one is starting, or ends, or has stopped answering
            if not self._try():
                self._wait_from_now(START_S)
        else:
            self._give_up(words.EXITS.get(code, words.BROKEN))

    def _on_link(self, role: str) -> None:
        if role != words.ROLE or self._over or self._socket is not None:
            return
        if self._link.is_running(words.ROLE):
            self._try()
        elif self._wanted and not self._room.isActive():
            self._waits_since = None
            self._start()

    def _give_up(self, reason: str) -> None:
        """Nobody is there and nobody will come."""
        self._wanted, self._goes_on, self._waits_since = False, False, None
        self._tell(NONE, reason)
        self._refuse_held(reason)

    def _refuse_held(self, reason: str) -> None:
        held, self._held = self._held, []
        for wish in held:
            self._refuse(wish, reason)

    # what it says -----------------------------------------------------------------------------------------------------------
    def _on_bytes(self) -> None:
        if self._socket is None:
            return
        try:
            for message in self._reader.feed(self._socket.readAll().data()):
                self._take(message)
                if self._socket is None:
                    return
        except Nonsense as exc:
            logger.warning("[MUSIC_LINK] nonsense from the music's process: %s", exc)
            self._drop()
            self._give_up("The player says something this app does not understand.")

    def _take(self, message: dict[str, Any]) -> None:
        self._waits_since = None
        if self.reason == SILENT:
            self._tell(self.presence)
        say = message["say"]
        if self.process is None:
            if not words.is_hello(message) or not isinstance(message.get("run"), str):
                raise Nonsense("it did not say hello")
            self._meet(message)
        elif say == "state":
            self.state = message
            self.changed.emit()
        elif say == "answer":
            self._open.pop(message.get("n"), None)
            self.answered.emit(message["n"], message)
        elif say == "news":
            self._news = message["number"]
            self.news.emit(message)
        elif say == "ask":
            self.asked.emit(message)
        elif say == "end":
            self._ended = message
            self._on_lost()

    def _meet(self, hello: dict[str, Any]) -> None:
        self.process, self._met, self._wanted = hello, hello["process"], False
        if hello["run"] != self._run:
            self._run, self._news = hello["run"], hello.get("news", 0)
        if self._over:
            return
        full = hello["full"]
        logger.info("[MUSIC_LINK] connected to the music's process (pid %d, version %s, language %d)", hello["process"],
                    hello["version"], full)
        # An older process makes room for this app's own, if it may start one. What the old one does not know waits for that.
        makes_room = full < self._full and self._product.starts_the_music
        held, self._held = self._held, []
        for wish in held:                                     # before any wish of this moment: the numbers only rise
            if full == self._full or words.WISHES[wish["do"]].basic:
                self._write(wish)
            elif makes_room:
                self._held.append(wish)
            else:
                self._refuse(wish, f"{self._product.name} is older than the player and needs an update for this.")
        if makes_room:
            self._ask_for_room(now=bool(self._held))
            self._tell(OLDER)
        elif full != self._full:
            self._tell(NEWER if full > self._full else OLDER)
        else:
            self._tell(HERE if hello["session"] == words.this_session() else ELSEWHERE)
        if self._goes_on:
            self._goes_on = False
            if not any(wish["do"] in ("open", "song", "pause") for wish in held):
                self.send("play")                             # the listener's press is handed on with the song

    def _ask_for_room(self, *, now: bool) -> None:
        if not self._asked_room or now:
            self._asked_room = self._wanted = True
            self._number += 1
            self._write({"say": "wish", "n": self._number, "do": "make_room", "now": now})

    def _on_lost(self) -> None:
        """The connection is over, by its own last word, or because it is dead, or before it said anything."""
        if self._socket is None:
            return
        if self._over:
            return self._drop()
        ended, met = self._ended, self.process is not None
        unanswered = list(self._open)
        asked_room = self._asked_room
        self._drop()
        for n in unanswered:
            self.answered.emit(n, {"say": "answer", "n": n, "done": False, "reason": "The player has stopped."})
        if not met:                                           # it was just going
            if self._wanted or any(words.WISHES[wish["do"]].starts for wish in self._held):
                self._wanted = True
                return self._start_when_free()
            self._tell(NONE)
            return self._refuse_held(NOBODY)
        if ended is None:
            return self._on_death()
        logger.info("[MUSIC_LINK] the music's process has ended: %s", ended.get("why"))
        if ended.get("why") == "room" and not asked_room:
            self._room.start(round(ROOM_S * 1000))            # a newer app starts the next one, and this one only waits
            return self._tell(STARTING)
        self._goes_on = asked_room and ended.get("played") is True
        self._wanted = asked_room or bool(self._held)
        self._start_when_free() if self._wanted else self._tell(NONE)

    def _on_death(self) -> None:
        """It went without a word. It is started once more, paused, with its queue and its place."""
        again, self._died = time.monotonic() - self._died < DEATHS_S, time.monotonic()
        logger.warning("[MUSIC_LINK] the music's process has died%s", " again" if again else "")
        if again:
            return self._give_up("The player has stopped twice within a minute.")
        if self._product.starts_the_music:
            self._wanted = True
            return self._start_when_free()
        self._tell(NONE)

    def _start_when_free(self) -> None:
        """At once, or when the link says that the old one is gone: until then it has the lock."""
        self._tell(STARTING)
        if self._link is None or not self._link.is_running(words.ROLE):
            self._start()

    def _on_room_over(self) -> None:
        if self._socket is None and not self._try():
            self._start() if self._wanted else self._tell(NONE)

    def _drop(self) -> None:
        socket, self._socket = self._socket, None
        self.process, self.state, self._ended, self._waits_since = None, None, None, None
        self._open.clear()
        self._watch.stop()
        if socket is not None:
            socket.disconnected.disconnect(self._on_lost)
            socket.abort()
            socket.deleteLater()

    # wishes and their answers -----------------------------------------------------------------------------------------------
    def _write(self, wish: dict[str, Any]) -> None:
        self._open[wish["n"]] = time.monotonic()
        self._socket.write(packed(wish))
        self._look_again()

    def _refuse(self, wish: dict[str, Any], reason: str) -> int:
        """Told a moment later, so that whoever sent it knows the number already."""
        answer = {"say": "answer", "n": wish["n"], "done": False, "reason": reason}
        QTimer.singleShot(0, self, lambda: self.answered.emit(answer["n"], answer))
        return wish["n"]

    def _wait_from_now(self, seconds: float) -> None:
        """For a process that says nothing yet."""
        self._waits_since = time.monotonic() + seconds - ANSWER_S
        self._watch.stop()
        self._look_again()

    def _look_again(self) -> None:
        since = [*self._open.values(), *([self._waits_since] if self._waits_since is not None else [])]
        if since and not self._watch.isActive():
            self._watch.start(max(0, round((min(since) + ANSWER_S - time.monotonic()) * 1000)) + 1)

    def _on_watch(self) -> None:
        since = [*self._open.values(), *([self._waits_since] if self._waits_since is not None else [])]
        if since and time.monotonic() - min(since) >= ANSWER_S:
            logger.warning("[MUSIC_LINK] the music's process does not answer")
            self._tell(self.presence, SILENT)
        else:
            self._look_again()

    def _tell(self, presence: str, reason: str = "") -> None:
        if (presence, reason) != (self.presence, self.reason):
            self.presence, self.reason = presence, reason
            self.changed.emit()

    # its end ----------------------------------------------------------------------------------------------------------------
    def retire(self, *, failed: bool) -> None:
        """The app goes. Its user has closed it, so the music hears "I close" and the app waits for the answer, a second at
        most. ``failed``: the app could not go on. Then it leaves without the word, and the music plays on."""
        self._over = True
        if self._link is not None:
            self._link.changed.disconnect(self._on_link)
        if self._socket is not None and not failed:
            self._say_goodbye()
        self._drop()
        if self._started is not None:
            self._started.forget()

    def _say_goodbye(self) -> None:
        self._number += 1
        goodbye, heard, until = self._number, [], time.monotonic() + CLOSE_S
        self.answered.connect(lambda n, _answer: heard.append(n))
        self._socket.readyRead.disconnect(self._on_bytes)
        self._write({"say": "wish", "n": goodbye, "do": "close"})
        while goodbye not in heard and self._socket is not None and (left := until - time.monotonic()) > 0:
            if not self._socket.bytesAvailable() and not self._socket.waitForReadyRead(round(left * 1000)):
                break
            self._on_bytes()
        if goodbye not in heard:
            logger.warning("[MUSIC_LINK] no answer to \"I close\": the music may play on for a while")
