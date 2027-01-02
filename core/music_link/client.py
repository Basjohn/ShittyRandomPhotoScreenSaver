"""The one client an app has: its connection to the music's process, and what it last heard. A service of the app's kernel
(``core.application_services``), leased by whatever shows or steers the music, so it outlives the displays. It has no queue, no
playing state and no library of its own.

    client.changed.connect(show)             # client.state, client.presence, client.reason
    n = client.send("volume", volume=0.5)    # client.answered(n, answer) follows, always
    client.need()                            # this page needs the process: start it, if this app may

A face never waits for an answer: it shows the wish at once, and takes it back with the reason if it is refused.

**Where it stands is one field,** ``_at``, and ``_go`` alone changes it. ``_seek`` is the way from nobody to somebody: call the
one that is there, else start one, else wait for the one that is on its way.

    AWAY       nobody is there, and nobody here waits for one
               a page needs it, or a wish that starts it ........ _seek
               the link says that the music came ................ CALLED
    CALLED     there is a connection, and it has not said hello
               its hello ........................................ MET
               lost: somebody waits ............................. _seek, three times; nobody does: AWAY
    MET        it is there, and says what it is (HERE, ELSEWHERE, OLDER, NEWER)
               it ends for this app's own newer one ............. _seek
               it ends for the newer one of another app ......... ROOM
               it ends for another reason ....................... AWAY, or _seek for a wish that came meanwhile
               it dies .......................................... _seek; a second time within a minute: AWAY
    ROOM       a newer app starts the next one, and this older one leaves it the time
               the link says that the music came ................ CALLED
               nobody came ...................................... _seek or AWAY
    STARTING   the process this app has started has not been reached yet
               the link says that the music came ................ CALLED
               it ended: another has the lock ................... WAITING; nobody has it any more: _seek
               it ended because nobody came (this app was held up)  _seek
               it ended for another reason ...................... AWAY, with the reason
    WAITING    somebody else has the lock, or the last one of ours has not ended: one that comes, goes or hangs
               the link says that the music came ................ CALLED; that it went, or ours has ended: _seek
               nobody came, and nobody has the lock any more .... _seek
    OVER       this app goes

Whoever stays away too long in CALLED, STARTING or WAITING, or leaves a wish unanswered, "does not answer" (``SILENT``). That is a
reason beside the state and changes none: the next word takes it back. ``restart`` is its user's way out.

**Nobody asks on a timer.** The pipe is tried once for each piece of news. The one timer is a single shot for what does not come.
GUI thread only.
"""
from __future__ import annotations

import os
import time
from collections.abc import Sequence
from enum import Enum, auto
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from core.logging.logger import get_logger
from core.music_link import words
from core.music_link.connection import Connection
from core.music_link.start import Started, command, end_process, let_come_forward
from core.music_link.where import holder
from core.product import Product
from core.running_apps import RunningApps

logger = get_logger(__name__)

#: So long an answer may take before a face says that the player does not answer.
ANSWER_S = 5.0
#: And so long a start may take, on a slow disk with a cold cache: its own, or that of another app's.
START_S = 15.0
#: The app waits so long for the answer to its "I close".
CLOSE_S = 1.0
#: After a second death within this time the process stays down.
DEATHS_S = 60.0
#: So often in a row a process may be lost before its hello. It was just going, and that is so once or twice.
UNMET_MOST = 3
#: An older window leaves the newer one this long to start its own process.
ROOM_S = 10.0

NONE, STARTING, HERE, ELSEWHERE, OLDER, NEWER = "none", "starting", "here", "elsewhere", "older", "newer"
SILENT, NOBODY = "The player does not answer.", "The player is not running."


class At(Enum):
    AWAY, CALLED, MET, ROOM, STARTING, WAITING, OVER = (auto() for _ in range(7))


#: What a face is told of each. MET says it itself, and CALLED, a moment, changes nothing.
_PRESENCE = {At.AWAY: NONE, At.ROOM: STARTING, At.STARTING: STARTING, At.WAITING: STARTING}


class MusicClient(QObject):
    # The messages go as ``object``: what Qt knows as a ``dict`` comes out with every name mended that is no proper text.

    #: The state, the presence or its reason is another one.
    changed = Signal()
    #: What became of a wish: its number, and the answer (``done``, ``reason``, and what was asked for).
    answered = Signal(int, object)
    #: What must not be lost (``words``, ``news``).
    news = Signal(object)
    #: Another window wishes that this one shows something: the wish. ``reply`` answers it, and it has to be answered.
    asked = Signal(object)

    def __init__(self, product: Product, link: RunningApps | None, *, shows: Sequence[str] = (),
                 parent: QObject | None = None) -> None:
        """``shows``: what this app can bring to the screen (``words.SHOWS``). ``link``: what the app's kernel knows of our
        other apps. Without it nobody tells when to try again."""
        super().__init__(parent)
        self._product, self._link, self._shows, self._full = product, link, list(shows), words.FULL
        self.state: dict[str, Any] | None = None
        #: The process as it has introduced itself. None: there is none.
        self.process: dict[str, Any] | None = None
        self.presence, self.reason = NONE, ""
        self._at, self._since = At.AWAY, time.monotonic()
        # What belongs to one connection, and goes with it.
        self._connection: Connection | None = None
        self._ended: dict[str, Any] | None = None            # its "I end"
        self._asked_room = False
        # What outlives it.
        self._number = 0
        self._needed = False                                 # a page waits for a process
        self._held: list[tuple[int, dict[str, Any]]] = []    # wishes for one that is still to come, with their numbers
        self._goes_on = False                                # the last one played when it made room: so does the next one
        self._started: Started | None = None                 # the process of ours that has not ended
        self._taken = False                                  # it has ended because another one had the lock
        self._run, self._news = "", 0                        # the last one there was a connection to, and its last news
        self._died = -DEATHS_S
        self._unmet = 0                                      # so often in a row nobody came to a hello
        self._watch = QTimer(self, singleShot=True)
        self._watch.timeout.connect(self._on_watch)
        if link is not None:
            link.changed.connect(self._on_link)
        self._call()

    # what a face does -------------------------------------------------------------------------------------------------------
    def need(self) -> None:
        """Something is asked of the process that only it has: start it if it is not there, and if this app may."""
        self._needed = self._at is not At.MET
        if self._at is At.AWAY:
            self._seek()

    def send(self, do: str, **values: Any) -> int:
        """A wish. Its number, under which ``answered`` tells what became of it."""
        self._number += 1
        n, wish, kind = self._number, {"do": do, **values}, words.WISHES[do]
        if kind.seen and "seen" not in wish:
            song = self.state and self.state["song"]
            if not song:
                return self._refuse(n, "There is nothing to play.")
            wish["seen"] = song["id"]
        if "paths" in wish:
            wish["paths"] = [os.path.abspath(path) for path in wish["paths"]]       # its folder is another one
        if self._at is At.MET:
            if kind.basic or self.process["full"] == self._full:
                self._write(n, wish)
            elif self.presence == NEWER:
                return self._refuse(n, self._too_old)
            elif not self._product.starts_the_music:
                return self._refuse(n, "Only the Dashboard and the player can do this.")
            else:                                             # an older one does not know it: a new one, now and not after the song
                self._held.append((n, wish))
                self._ask_for_room(now=True)
        elif self._at is At.CALLED:                           # its hello comes at once, and says what it understands
            self._held.append((n, wish))
        elif self._at is not At.OVER and (kind.starts or self._held):
            self._held.append((n, wish))
            self.need()
        else:
            return self._refuse(n, NOBODY)
        return n

    def reply(self, ask: dict[str, Any], *, done: bool, reason: str = "") -> None:
        """To ``asked``: whether this window has shown it, and why not."""
        if self._connection is not None:
            self._connection.say({"say": "answer", "n": ask["n"], "done": done, "reason": reason})

    def restart(self) -> None:
        """Its user has said so: the process that does not answer is ended and another one started, paused at its place. It is
        the one that is connected, or the one that has the lock, or one of ours that has come to neither."""
        who = self.process or holder()
        pid = who["process"] if who else self._started.process.pid if self._started else None
        if pid is not None and not end_process(pid):
            return self._tell(self.presence, "The player that does not answer could not be ended.")
        unanswered = self._let_go()
        self._died = -DEATHS_S
        self._needed = True
        self._seek()
        self._have_stopped(unanswered)

    # where it stands --------------------------------------------------------------------------------------------------------
    def _go(self, at: At, *, presence: str = "", reason: str = "") -> None:
        """The state is this one now. The last thing its callers do, for whoever hears of it may wish something at once."""
        self._at, self._since = at, time.monotonic()
        before = self.presence, self.reason
        self.presence, self.reason = presence or _PRESENCE.get(at, self.presence), reason
        self._look_again()
        if (self.presence, self.reason) != before:
            self.changed.emit()

    def _seek(self) -> None:
        """Somebody is to be there."""
        if self._call():
            return
        if not self._product.starts_the_music:
            return self._give_up(NOBODY)
        if self._started is not None or self._link is not None and self._link.is_running(words.ROLE):
            return self._go(At.WAITING)                       # it still has the lock: its end, or a word of its, is waited for
        try:
            self._started = Started(command(self._product.name), self._on_exit, self)
        except OSError as exc:
            logger.warning("[MUSIC_LINK] the music's process could not be started: %s", exc)
            return self._give_up(words.BROKEN)
        self._go(At.STARTING)

    def _call(self) -> bool:
        """Whether there is a connection now."""
        if self._connection is not None:
            return True
        if self._at is At.OVER or (connection := Connection.to_the_music(self)) is None:
            return False
        self._connection = connection
        connection.said.connect(self._take)
        connection.lost.connect(self._on_lost)
        connection.say(words.hello(self._product.name, full=self._full, shows=self._shows, heard=[self._run, self._news]))
        self._go(At.CALLED)
        return True

    def _give_up(self, reason: str) -> None:
        """Nobody is there and nobody will come."""
        self._needed = self._goes_on = self._taken = False
        self._unmet = 0
        held, self._held = self._held, []
        self._go(At.AWAY, reason=reason)
        for n, _wish in held:
            self._refuse(n, reason or NOBODY)

    def _on_link(self, role: str) -> None:
        if role != words.ROLE:
            return
        if self._link.is_running(words.ROLE):
            self._call()
        elif self._at is At.WAITING:
            self._seek()

    def _on_exit(self, code: int) -> None:
        """The process of ours has ended."""
        self._started = None
        if self._at is At.WAITING:                            # it was the one before
            self._seek()
        elif self._at is At.STARTING:
            if code == words.TAKEN:
                # Another one comes, hangs or goes. If it went just now, its sign at the link did so before this: nobody would tell
                # again. Asked once only, for a lock may be held without a text.
                again, self._taken = self._taken, True
                if not self._call():
                    self._go(At.WAITING) if again or self._link and self._link.is_running(words.ROLE) or holder() else self._seek()
            elif code == 0:
                self._seek()
            else:
                self._give_up(words.EXITS.get(code, words.BROKEN))

    def _on_lost(self, nonsense: str) -> None:
        """The connection is over, by its own last word, or because it is dead, or before it said anything."""
        at, ended, asked_room = self._at, self._ended, self._asked_room
        unanswered = self._let_go()
        if nonsense:
            self._give_up("The player says something this app does not understand. One of the two needs an update.")
        elif at is At.CALLED:                                 # it was just going, or it dies before it can say who it is
            self._unmet += 1
            starts = self._needed or any(words.WISHES[wish["do"]].starts for _n, wish in self._held)
            if starts and self._unmet <= UNMET_MOST:
                self._seek()
            else:
                self._give_up(words.BROKEN if starts else "")
        elif ended is None:
            self._on_death()
        else:
            logger.info("[MUSIC_LINK] the music's process has ended: %s", ended.get("why"))
            if ended.get("why") == "room" and not asked_room:
                self._go(At.ROOM)
            else:
                self._needed, self._goes_on = asked_room, asked_room and ended.get("played") is True
                self._seek() if asked_room or self._held else self._go(At.AWAY)
        self._have_stopped(unanswered)

    def _on_death(self) -> None:
        """It went without a word. It is started once more, paused, with its queue and its place."""
        again, self._died = time.monotonic() - self._died < DEATHS_S, time.monotonic()
        logger.warning("[MUSIC_LINK] the music's process has died%s", " again" if again else "")
        if again:
            self._give_up("The player has stopped twice within a minute. Play starts it again.")
        elif self._product.starts_the_music:
            self._needed = True
            self._seek()
        else:
            self._give_up("")

    def _let_go(self) -> list[int]:
        """Of the connection. The wishes that have no answer and will get none."""
        connection, self._connection = self._connection, None
        self.process = self.state = self._ended = None
        self._asked_room = False
        if connection is None:
            return []
        connection.close()
        return connection.unanswered

    def _have_stopped(self, unanswered: list[int]) -> None:
        for n in unanswered:
            self.answered.emit(n, _refused(n, "The player has stopped."))

    # what it says -----------------------------------------------------------------------------------------------------------
    def _take(self, message: dict[str, Any]) -> None:
        say = message["say"]
        if self._at is At.CALLED:
            if words.is_hello(message) and isinstance(message.get("run"), str):
                self._meet(message)
            else:
                self._connection.close()
                self._on_lost("it did not say hello")
            return
        if say == "state":
            self.state = message
            self.changed.emit()
        elif say == "answer" and message["n"] is not None:
            self.answered.emit(message["n"], message)
        elif say == "news":
            self._news = message["number"]
            self.news.emit(message)
        elif say == "ask":
            self.asked.emit(message)
        elif say == "end":
            self._ended = message
        if self._at is At.MET:
            if self.reason == SILENT and not self._is_overdue():
                self._tell(self.presence)
            self._look_again()

    def _meet(self, hello: dict[str, Any]) -> None:
        self.process, self._needed, self._taken, self._unmet = hello, False, False, 0
        if hello["run"] != self._run:
            self._run, self._news = hello["run"], hello.get("news", 0)
        full = hello["full"]
        logger.info("[MUSIC_LINK] connected to the music's process (pid %d, version %s, language %d)", hello["process"],
                    hello["version"], full)
        # An older process makes room for this app's own, if it may start one. What the old one does not know waits for that.
        makes_room = full < self._full and self._product.starts_the_music
        held, self._held = self._held, []
        refused = []
        for n, wish in held:
            if full == self._full or words.WISHES[wish["do"]].basic:
                self._write(n, wish)
            elif makes_room:
                self._held.append((n, wish))
            else:
                refused.append(n)
        goes_on, self._goes_on = self._goes_on, False
        if goes_on and not any(wish["do"] in ("open", "song", "pause") for _n, wish in held):
            self._connection.wish({"do": "play"})             # the listener's press is handed on with the song
        if makes_room:
            self._ask_for_room(now=bool(self._held))
        self._go(At.MET, presence=OLDER if full < self._full else NEWER if full > self._full else
                 HERE if hello["session"] == words.this_session() else ELSEWHERE)
        for n in refused:
            self._refuse(n, self._too_old)

    def _ask_for_room(self, *, now: bool) -> None:
        if not self._asked_room or now:
            self._asked_room = True
            self._connection.wish({"do": "make_room", "now": now})
            self._look_again()

    # wishes and their answers -----------------------------------------------------------------------------------------------
    def _write(self, n: int, wish: dict[str, Any]) -> None:
        other = wish["do"] == "come_forward"                  # its answer is another window's, and not the process's
        if other:
            let_come_forward(self.state, wish["show"])
        self._connection.wish(wish, n, waits=not other)
        self._look_again()

    @property
    def _too_old(self) -> str:
        return "This app is older than the player and needs an update for this."

    def _refuse(self, n: int, reason: str) -> int:
        """Told a moment later, so that whoever sent it knows the number already."""
        QTimer.singleShot(0, self, lambda: self.answered.emit(n, _refused(n, reason)))
        return n

    def _due(self) -> float | None:
        """When somebody has been silent for too long."""
        if self._at is At.MET:
            since = self._connection.waits_since
            return None if since is None else since + ANSWER_S
        limit = {At.CALLED: ANSWER_S, At.STARTING: START_S, At.WAITING: START_S, At.ROOM: ROOM_S}.get(self._at)
        return None if limit is None else self._since + limit

    def _is_overdue(self) -> bool:
        return (due := self._due()) is not None and time.monotonic() >= due

    def _look_again(self) -> None:
        due = self._due()
        if due is None or self.reason == SILENT:              # said already, until there is a word of its
            self._watch.stop()
        else:
            self._watch.start(max(0, round((due - time.monotonic()) * 1000)) + 1)

    def _on_watch(self) -> None:
        if not self._is_overdue():
            return self._look_again()
        if self._at is At.ROOM:
            return self._seek() if self._needed or self._held else self._go(At.AWAY)
        if self._at in (At.STARTING, At.WAITING) and self._call():       # it had come, and nobody had said so
            return
        if (self._at is At.WAITING and self._started is None and not self._unmet
                and not (self._link and self._link.is_running(words.ROLE)) and holder() is None):
            self._unmet += 1                                  # once: a lock may be held by somebody whose name is not there
            return self._seek()                               # another app's died before it was there, and nobody has told
        logger.warning("[MUSIC_LINK] the music's process does not answer")
        self._tell(self.presence, SILENT)

    def _tell(self, presence: str, reason: str = "") -> None:
        if (presence, reason) != (self.presence, self.reason):
            self.presence, self.reason = presence, reason
            self.changed.emit()

    # its end ----------------------------------------------------------------------------------------------------------------
    def retire(self, *, failed: bool) -> None:
        """The app goes. Its user has closed it, so the music hears "I close" and the app waits for the answer, a second at
        most. ``failed``: the app could not go on. Then it leaves without the word, and the music plays on."""
        self._at = At.OVER
        self._watch.stop()
        if self._link is not None:
            self._link.changed.disconnect(self._on_link)
        if self._connection is not None:
            self._connection.said.disconnect(self._take)
            self._connection.lost.disconnect(self._on_lost)
            if not failed and not self._connection.say_goodbye(CLOSE_S):
                logger.warning("[MUSIC_LINK] no answer to \"I close\": the music may play on for a while")
            self._let_go()
        if self._started is not None:
            self._started.forget()


def _refused(n: int, reason: str) -> dict[str, Any]:
    return {"say": "answer", "n": n, "done": False, "reason": reason}
