"""``PlaybackService``: the one that steers the engine. It alone numbers the core's commands, gives it the song that plays and the
one behind it, and makes of what the core tells the one state that every window gets.

It lives on the thread that decides. Whatever may take long goes to the helpers: a file is looked at there, and what it says of
itself and what was measured of it come back later.

**A person's act arrives in one place,** ``_press``: Play, a song that is picked, files that are opened to be heard. It alone
opens the way to a device. A start, a kept queue and a restart after a crash come up paused and press nothing.
"""
from __future__ import annotations

import os
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from core.logging.logger import get_logger
from core.music_link.words import OURS, readable
from smp.audio.ring_layout import RING_ABI
from smp.host.helper import Helper
from smp.host.queue import REPEATS, Entry, QueueController

logger = get_logger(__name__)

#: The slider's place at the very first start, and what it means: even steps of loudness, from -60 dB to the file's own numbers.
FIRST_VOLUME, LEAST_DB = 5 / 6, -60.0       # -10 dB, as the operator asked for the test player
#: Somebody who computes the place from an older state is not wrong by more than this.
NEAR_S = 0.05
#: After so many songs in a row that cannot be played it stops, instead of running through a library whose drive is gone.
FAILS_MOST = 20
#: The core keeps its last 64 answers. So many commands are on the way at most, and what else it has to tell finds room beside
#: them: two songs that are over, a device that failed. So none is lost, however long this thread is held up.
ON_THE_WAY_MOST = 32
#: Of these the last one counts. One that waits is replaced by the next, so a slider never runs behind the hand.
_LAST_COUNTS = ("volume", "mute")
#: Previous goes back to the song's own beginning when more of it than this was heard.
HEARD_S = 3.0
#: So many files are remembered with what they say and what was measured of them, until the library keeps that.
KNOWN_MOST = 500
STOPPED = "The player stopped while it was opening {}."
_MEASURED = ("loudness", "peak", "mixture", "line", "voice")


def level_of(volume: float) -> float:
    return 0.0 if volume <= 0 else 10.0 ** (LEAST_DB * (1.0 - volume) / 20.0)


class PlaybackService:
    """``changed()``: the state may be another one. ``news(what, ...)``: something that must not be lost. ``moved()``: another
    song is the current one, or the last is over. ``later(call, *args)`` has the deciding thread do it. ``doubts(opening,
    shunned)``: these songs are being opened or measured now, and if the process dies, it was one of them; those have ended it
    before, and nobody has tried them since."""

    def __init__(self, engine: Any, core: Any, *, silent: bool, changed: Callable[[], None], news: Callable[..., None],
                 moved: Callable[[], None], later: Callable[..., None], doubts: Callable[[list[str], list[str]], None] = lambda *_ids: None) -> None:
        self.queue = QueueController()
        self.wanted = False                                  # what the listener wants
        self.only_this = False                               # nothing is given to follow: the process ends with this song
        self.trouble = ""
        self.player = OURS
        self.volume, self.muted = FIRST_VOLUME, False
        self._engine, self._core, self._silent = engine, core, silent
        self._changed, self._news, self._moved, self._later, self._doubts = changed, news, moved, later, doubts
        self._doubted: list[Entry] = []
        self._shunned: set[int] = set()                      # entries that have ended the process before this one
        self._untried = False                                # behind such an end: the core has nothing until a hand acts
        self._number = self._track = self._seen = 0
        self._on_the_way = 0                                 # commands without an answer
        self._waiting: deque[tuple[int, str, dict[str, Any]]] = deque()       # and those that wait for their turn
        # The tracks the engine has, each with the command that gave it: the one that plays, and the one behind it.
        self._now: tuple[int, Entry, int] | None = None
        self._next: tuple[int, Entry, int] | None = None
        self._was_next = False                               # the one that plays was given as the one behind another
        self._unfit: int | None = None                       # an entry that cannot follow. In its turn it is tried once more
        self._broken = False                                 # the current one cannot be played. Play tries again
        self._hushed = False
        self._fails = 0
        self._at_open: tuple[float, int] | None = None       # a place for a song whose rate is not known yet, or only thought to be
        self._sought: tuple[float, int] | None = None        # a place the engine was sent to and has not reached, and the command
        self._hands: deque[tuple[str, object]] = deque(maxlen=64)       # which song became the current one, and by whose hand
        self._files: dict[str, dict[str, Any]] = {}          # by path: mark, said, measured
        self._asked: dict[str, tuple[Any, Any]] = {}               # what is being found out about a file now
        self._asker = Helper("music asks")
        self._place = {"at": 0.0, "moment": time.perf_counter_ns(), "speed": 0.0}
        self._send("sound", gain="track")
        self._send("ring", on=True)
        self._send("pause")                                  # also for what is still to come
        self._send("volume", level=level_of(self.volume))
        self._ask_state()

    def _ask_state(self) -> None:
        self._state, self._as_of = self._engine.state(), time.perf_counter_ns()

    # the wishes. Each gives None, or why it is refused ------------------------------------------------------------------------
    def play(self) -> str | None:
        if self.queue.current is None:
            return "There is nothing to play. Open some music first."
        self.player, self.trouble, self._fails = OURS, "", 0
        if self._broken or self._untried:
            self._shunned.discard(self.queue.current.number)      # its user wants it all the same
            self._give_current(*(self._at_open or (0.0, 0)))
        self._press()
        return None

    def _press(self) -> None:
        """The listener's own act, and the only place in this program that tells the core of one. During the end it is only
        noted: the next process begins with it, or ``unhush`` does."""
        self.wanted = True
        if not self._hushed:
            self._send("play", press=True)
        self._changed()

    def pause(self) -> None:
        self.wanted = False
        self._send("pause")
        self._changed()

    def hush(self) -> None:
        """Silence before the end. What the listener wants is not changed by it, so ``unhush`` can take it back."""
        self._hushed = True
        self._send("pause")

    def unhush(self) -> None:
        """The end was taken back. The way to the device is open already if anything was heard."""
        self._hushed = False
        if self.wanted:
            self._send("play")

    @property
    def rests(self) -> bool:
        """Nothing is heard but perhaps the last of a fade, and for that the engine's own end waits."""
        return self._state["phase"] in ("empty", "paused", "ended")

    @property
    def output_open(self) -> bool:
        """The output is in use. After a pause it stays so for three seconds."""
        return self._state["open"]

    def step(self, do: str, seen: str, hand: object) -> str | None:
        """One song on or back, from the one that is ``seen``. Back is its own beginning first, if more than a moment of it was
        heard: so three quick presses from the middle of a song are its beginning and two songs back."""
        if not self._is_still(seen, hand):
            return "The song had changed already."
        if do == "previous" and not self._broken and self.place()[0] > HEARD_S:
            return self._go_to(0.0)
        go, stood = self.queue.next if do == "next" else self.queue.previous, self.queue.stand
        entry = self._passing_over(go)
        if entry is None:
            self.queue.go_back_to(stood)                     # it may have gone on to one that is passed over
            if do == "next" or self.queue.current is None:
                return "This is the last song." if self.queue.current else "There is nothing to play."
            return self._go_to(0.0)                          # before the first there is its beginning
        self.trouble, self._fails = "", 0                    # that was the song before
        self._jumped(hand)
        return None

    def _passing_over(self, go: Callable[[], Any]) -> Any:
        """``go``, and on as long as it leads to a song that has ended the process."""
        gone = go()
        for _ in self._shunned:
            if not gone or self.queue.current.number not in self._shunned:
                break
            gone = go()
        return gone

    def _is_still(self, seen: str, hand: object) -> bool:
        """Whether nobody but this hand has changed the song since."""
        for song, by in reversed(self._hands):
            if song == seen:
                return True
            if by is not hand:
                return False
        return False

    def choose_song(self, name: str, hand: object) -> str | None:
        entry = self.queue.by_id(name)
        if entry is None:
            return "This song is not in the queue any more."
        self.queue.choose(entry.number)
        self._shunned.discard(entry.number)
        self.player, self.trouble, self._fails = OURS, "", 0
        self._jumped(hand)
        self._press()
        return None

    def seek(self, place: float, seen: str) -> str | None:
        if seen != self.queue.id_of(self.queue.current):
            return "The song had changed already."
        return self._go_to(place)

    def _go_to(self, place: float) -> str | None:
        if not self._untried and (self._broken or self._now is None):
            return "This song cannot be played."
        form = self._format()
        if form is None:
            self._at_open = place, 0
            self._changed()
            return None
        frame = self._frame(place, form["rate"])
        self._sought = frame / form["rate"], self._send("seek", track=self._now[0], frame=frame)
        self._changed()
        return None

    def set_volume(self, volume: float) -> None:
        self.volume = float(volume)
        self._send("volume", level=level_of(self.volume))
        self._changed()

    def mute(self, on: bool) -> None:
        self.muted = on
        self._send("mute", on=on)
        self._changed()

    def choose_player(self, player: str) -> None:
        """Another player is shown and steered: ours is silent."""
        self.player = player
        if player != OURS and self.wanted:
            self.pause()
        self._changed()

    def set_repeat(self, repeat: str) -> None:
        assert repeat in REPEATS
        self.queue.repeat = repeat
        self._give_next()
        self._changed()

    def shuffle(self, on: bool) -> None:
        self.queue.set_shuffled(on)
        self._give_next()
        self._changed()

    def open(self, songs, source: tuple[str, str], *, play: bool, hand: object) -> None:
        """These in place of the queue. What is heard goes on until the first of them can be."""
        self.queue.open(songs, source)
        self.trouble, self._fails = "", 0
        self._jumped(hand)
        if play:
            self.player = OURS
            self._press()

    def add(self, songs, hand: object) -> None:
        empty = self.queue.current is None
        self.queue.add(songs)
        if empty:
            self._jumped(hand)
        else:
            self._give_next()
            self._changed()

    def remove(self, names: list[str], hand: object) -> str | None:
        """These go out of the queue. If the current one is among them, what comes behind it is the current one now."""
        numbers = [entry.number for name in names if (entry := self.queue.by_id(name))]
        if not numbers:
            return "This song is not in the queue any more."
        current = self.queue.current
        goes_on = self.queue.remove(numbers)
        if self.queue.current is current:
            self._give_next()
            self._changed()
            return None
        if not goes_on and self.wanted:
            self.wanted = False
            self._send("pause")
        self.trouble, self._fails = "", 0
        self._jumped(hand)
        return None

    def move(self, names: list[str], before: str) -> str | None:
        """These stand before that one now, or behind all others for ``''``. What plays goes on."""
        numbers, there = [entry.number for name in names if (entry := self.queue.by_id(name))], self.queue.by_id(before)
        if not numbers or before and there is None:
            return "This song is not in the queue any more."
        self.queue.move(numbers, there and there.number)
        self._give_next()
        self._changed()
        return None

    # the engine gets its songs ------------------------------------------------------------------------------------------------
    def begin(self, entry_place: float, rate: int, killed: list[str] = ()) -> None:
        """What was kept is there: its song at its place, paused. ``killed``: the songs of which one has ended the process before
        this one. Then the core gets nothing at all until a hand acts: with two such songs every start would end over the one or
        the other, and nobody could open anything else. Song and place stay, for a PC that loses its power leaves the same words
        behind, and the song is innocent."""
        self._shunned = {entry.number for name in killed if (entry := self.queue.by_id(name))}
        current = self.queue.current
        self._hands.append((self.queue.id_of(current), None))
        if self._shunned:
            killers = [self.queue.entry(number) for number in sorted(self._shunned)]
            self._untried, self._at_open = True, (entry_place, rate) if entry_place else None
            self.trouble = self._stopped_at(killers, tries=current if current.number in self._shunned else None)
            logger.warning("[MUSIC] the process before this one has died over %s", [entry.song.path for entry in killers])
            self._note_doubts()
        elif current is not None:
            self._give_current(entry_place, rate)
        self._changed()

    def _stopped_at(self, songs: list[Entry], *, tries: Entry | None) -> str:
        """For the listener: where it stopped, and what they can do. ``tries``: the one that Play opens again."""
        said = STOPPED.format(" or ".join(self._title(entry) for entry in songs))
        if tries is not None:
            return f"{said} Play tries {'it' if len(songs) == 1 else self._title(tries)} once more."
        return f"{said} {'It is' if len(songs) == 1 else 'They are'} passed over until you pick {'it' if len(songs) == 1 else 'one'}."

    def _jumped(self, hand: object) -> None:
        self._hands.append((self.queue.id_of(self.queue.current), hand))
        self._unfit = None
        self._give_current()
        self._moved()
        self._changed()

    def _give_current(self, place: float = 0.0, rate: int = 0) -> None:
        entry, ready = self.queue.current, self._next
        self._broken, self._next, self._at_open, self._sought = False, None, (place, rate) if place else None, None
        self._untried = False
        if entry is None:                                     # the last one was taken out of the queue
            self._now, self._was_next = None, False
            self._send("stop")
            return
        if entry.number in self._shunned:
            self._now, self._was_next, self._broken, self.wanted = None, False, True, False
            self.trouble = self._stopped_at([entry], tries=entry)
            self._send("stop")
            return
        self._doubt(entry)
        self._was_next = ready is not None and ready[1] is entry and not place
        if self._was_next:                                    # a jump to what is unpacked already
            self._now = ready[0], entry, self._send("track", track=ready[0])
        else:
            self._track += 1
            self._now = self._track, entry, self._send("track", track=self._track, path=entry.song.path,
                                                       frame=round(place * rate), measured=self._measured(entry))
        self._ask_about(entry)

    def _give_next(self) -> None:
        """What follows, as early as it is known, so that no gap is heard. Not before the current one is open: if that one
        fails while the player stands, the engine would go on to this one."""
        if self._now is None or self._format() is None:
            return
        entry = None if self.only_this else self.queue.following()
        if entry is not None and (entry.number == self._unfit or entry.number in self._shunned):
            entry = None
        given = self._next[1] if self._next else None
        if entry is given:
            return
        if entry is None:
            self._send("next", after=self._now[0])
            self._next = None
            return
        self._doubt(entry)
        self._track += 1
        number = self._send("next", track=self._track, path=entry.song.path, after=self._now[0], measured=self._measured(entry))
        self._next = self._track, entry, number
        self._ask_about(entry)

    def _doubt(self, entry: Entry | None = None) -> None:
        """This one is to be opened. Without one: some may be through by now."""
        now = self._now[1] if self._now and self._format() is None and not self._broken else None
        doubted = [one for one in self._doubted if one is now or one.song.path in self._asked]
        if entry is not None and entry not in doubted:
            doubted.append(entry)
        if doubted != self._doubted:
            self._doubted = doubted
            self._note_doubts()

    def _note_doubts(self) -> None:
        self._doubts([self.queue.id_of(one) for one in self._doubted],
                     [self.queue.id_of(entry) for number in sorted(self._shunned) if (entry := self.queue.entry(number))])

    def end_with_this(self, on: bool) -> None:
        self.only_this = on
        if self._now is None and self.queue.current is not None and not self._untried:
            self._give_current()
        self._give_next()

    def _send(self, kind: str, **wish: Any) -> int:
        """Its number. The order stays; only what the last one of counts may take the place of one that still waits."""
        if kind in _LAST_COUNTS:
            for number, waits, before in self._waiting:
                if waits == kind:
                    before.update(wish)
                    return number
        self._number += 1
        self._waiting.append((self._number, kind, wish))
        self._send_on()
        return self._number

    def _send_on(self) -> None:
        while self._waiting and self._on_the_way < ON_THE_WAY_MOST:
            number, kind, wish = self._waiting.popleft()
            self._on_the_way += 1
            self._engine.command(number, kind, **wish)

    # what the engine tells ----------------------------------------------------------------------------------------------------
    def hear(self) -> None:
        """The engine has something to say."""
        self._ask_state()
        state = self._state
        over: dict[int, dict[str, Any]] = {}
        for result in state["results"]:
            if result["serial"] > self._seen:
                self._seen = result["serial"]
                self._take(result, over)
        self._send_on()
        while self._now and self._now[0] in over:
            if not self._song_is_over(over[self._now[0]]):
                break
        form = self._format()
        if form is not None:
            if self._at_open:
                (place, rate), self._at_open = self._at_open, None
                if rate != form["rate"]:
                    self._go_to(place)
                else:                                         # it is opened there, and the engine says so a moment later
                    self._sought = place, 0
            if self._sought and not self._sought[1]:
                newest, _ = self._segment(*state["at"])
                if newest and abs(newest[2] / form["rate"] - self._sought[0]) < NEAR_S:
                    self._sought = None
            self._give_next()
            if state["phase"] == "playing":
                self._fails = 0
        self._doubt()
        self._changed()

    def _take(self, result: dict[str, Any], over: dict[int, dict[str, Any]]) -> None:
        kind, of = result["kind"], result["of"]
        if kind in ("track_ended", "track_failed"):
            if self._next and of == self._next[0] and kind == "track_failed":
                self._unfit, self._next = self._next[1].number, None
            else:
                over[of] = result
        elif kind == "output_failed":
            self.wanted, self.trouble = False, result["reason"]
            logger.warning("[MUSIC] the sound device failed: %s", result["reason"])
        else:
            self._on_the_way -= 1
            if self._sought and of == self._sought[1]:        # done is not there yet: the piece it begins with comes later
                self._sought = None if kind == "refused" else (self._sought[0], 0)
            if kind == "refused":
                logger.info("[MUSIC] the core refused command %d: %s", of, result["reason"])
                if self._next and of == self._next[2]:        # the song before it was over just then
                    self._next = None
                elif self._now and of == self._now[2]:
                    if self._was_next:                        # the same, told later than that the song was over
                        self._give_current()
                    else:
                        self._broken, self.trouble, self.wanted = True, result["reason"], False

    def _song_is_over(self, result: dict[str, Any]) -> bool:
        """Whether the next one is the current one now, which may be over already as well."""
        entry, name = self._now[1], self.queue.id_of(self._now[1])
        failed = result["kind"] == "track_failed"
        if failed or result["fault"]:
            self._news("failed", song=name, title=self._title(entry), reason=result["reason"])
            logger.warning("[MUSIC] %s: %s", entry.song.path, result["reason"])
        if failed:
            self._fails += 1
            if not self.wanted or self._fails >= min(len(self.queue), FAILS_MOST):
                self._broken = True
                self.trouble = result["reason"] if self._fails < 2 else (
                    f"The last {self._fails} songs could not be played. {self._title(entry)}: {result['reason']}")
                if self.wanted:
                    self.wanted = False
                    self._send("pause")
                return False
        else:
            self._news("ended", song=name, title=self._title(entry))
        follows = self._next
        goes_on = self._passing_over(self.queue.go_on)
        self._hands.append((self.queue.id_of(self.queue.current), None))
        self._unfit = None
        if self.only_this:
            self.wanted = self.wanted and goes_on
            self._now = self._next = None
            self._moved()
            return False
        if follows and goes_on:                               # the engine has gone on by itself
            self._now, self._next, self._was_next, self._at_open, self._sought = follows, None, True, None, None
            self._ask_about(follows[1])
        else:
            if not goes_on:
                self.wanted = False
                self._send("pause")
            self._give_current()
        self._moved()
        return bool(follows and goes_on)

    def _format(self) -> dict[str, Any] | None:
        """What the current song is made of, once the engine has opened it."""
        state = self._state
        return state["format"] if self._now and state["track"] == self._now[0] and state["format"]["rate"] else None

    def _frame(self, place: float, rate: int) -> int:
        frame, frames = round(place * rate), self._state["frames"]
        return min(frame, frames) if frames >= 0 else frame

    # what a file says and how loud it is --------------------------------------------------------------------------------------
    def _ask_about(self, entry: Entry) -> None:
        """On the helper, one after the other. What nobody waits for any more is stopped."""
        path = entry.song.path
        wanted = {one[1].song.path for one in (self._now, self._next) if one} | {path}
        for other in [other for other in self._asked if other not in wanted]:
            jobs = self._asked.pop(other)
            for job in jobs:
                job.stop()
            self._asker.leave(jobs)
        if path in self._asked:
            return
        jobs = self._asked[path] = (self._core.Probe(path), self._core.Measure(path))
        known = self._files.get(path, {})
        self._asker.submit(jobs, lambda: self._find_out(path, jobs, known.get("mark"), "measured" in known))

    def _find_out(self, path: str, jobs: tuple[Any, Any], mark: tuple[int, int] | None, measured: bool) -> None:
        """On the helper's thread."""
        try:
            try:
                now = os.stat(path)
                found = now.st_size, now.st_mtime_ns
            except OSError:
                found = 0, 0
            if found != mark:
                said = jobs[0].run()
                if said is not None:
                    self._later(self._learn, path, found, "said", {name: said[name] for name in ("title", "artist", "album")})
            if found != mark or not measured:
                loud = jobs[1].run()
                if loud is not None and loud["format"]["rate"]:
                    self._later(self._learn, path, found, "measured", {name: loud[name] for name in _MEASURED})
        except Exception:
            logger.exception("[MUSIC] nothing could be found out about %s", path)
        finally:
            self._later(self._asked_enough, path, jobs)

    def _asked_enough(self, path: str, jobs: tuple[Any, Any]) -> None:
        if self._asked.get(path) is jobs:
            del self._asked[path]
            self._doubt()

    def _learn(self, path: str, mark: tuple[int, int], what: str, found: dict[str, Any]) -> None:
        known = self._files.pop(path, {})
        if known.get("mark") != mark:
            known = {"mark": mark}
        known[what] = found
        self._files[path] = known                             # the one learned of last is forgotten last
        while len(self._files) > KNOWN_MOST:
            del self._files[next(iter(self._files))]
        if what == "measured":
            for one in (self._now, self._next):
                if one and one[1].song.path == path:
                    self._send("measured", track=one[0], measured=found)
        self._changed()

    def _measured(self, entry: Entry) -> dict[str, Any] | None:
        return self._files.get(entry.song.path, {}).get("measured")

    def _title(self, entry: Entry) -> str:
        said = self._files.get(entry.song.path, {}).get("said")
        return readable(said["title"] if said and said["title"] else os.path.splitext(os.path.basename(entry.song.path))[0])

    # what a window sees -------------------------------------------------------------------------------------------------------
    def state(self) -> dict[str, Any]:
        """All of it that is the music's own."""
        engine, entry, form = self._state, self.queue.current, self._format()
        phase = "empty" if entry is None else "paused" if self._broken else \
            {"playing": "playing", "opening": "opening"}.get(engine["phase"], "paused")
        song = None
        if entry is not None:
            said = self._files.get(entry.song.path, {}).get("said") or {}
            song = {"id": self.queue.id_of(entry), "title": self._title(entry), "artist": said.get("artist", ""),
                    "album": said.get("album", ""), "cover": "",
                    "length": engine["frames"] / form["rate"] if form and engine["frames"] >= 0 else None, "path": entry.song.path}
        return {
            "playing": self.wanted, "phase": phase, "song": song, "place": self._place_of(form), "volume": self.volume,
            "muted": self.muted, "player": self.player, "ring": {"name": engine["ring"], "format": RING_ABI},
            "waiting": engine["waiting"], "trouble": self.trouble, "silent": self._silent,
            "queue": {"name": self.queue.name, "count": len(self.queue), "repeat": self.queue.repeat,
                      "shuffled": self.queue.shuffled, "source": list(self.queue.source)},
        }

    def _place_of(self, form: dict[str, Any] | None) -> dict[str, Any]:
        """Where the song is, for everyone who computes on from it. The same one again as long as that is right."""
        now, state = self._as_of, self._state
        at, moment, speed = (self._at_open[0] if self._at_open else 0.0), now, 0.0
        if form is not None and self._sought:                # shown where it was sent, and not once more where it was
            return self._place_at(self._sought[0], time.perf_counter_ns(), 0.0)
        if form is not None and not self._at_open:
            track, frame = state["at"]
            runs = state["phase"] == "playing" and state["clock"]["pace"] > 0
            segment, still = self._segment(track, frame)
            if segment is None:
                at = frame / form["rate"] if track == state["track"] else 0.0
            else:
                at, speed = segment[2] / form["rate"], 1.0 if runs and segment[3] else 0.0
                moment = now + round(still * 1e9)
                if still <= 0 and track == state["track"]:
                    at, moment = frame / form["rate"], now
        return self._place_at(at, moment, speed)

    def _place_at(self, at: float, moment: int, speed: float) -> dict[str, Any]:
        before = self._place
        if before["speed"] == speed and abs(before["at"] + (moment - before["moment"]) * 1e-9 * speed - at) < NEAR_S:
            return before
        self._place = {"at": at, "moment": moment, "speed": speed}
        return self._place

    def _segment(self, track: int, frame: int) -> tuple[tuple[int, int, int, int] | None, float]:
        """The newest piece of the current song, and in how many seconds it begins to be heard: a jump or a new song is known
        a moment before the ear has it."""
        state = self._state
        pieces, stream = state["segments"], state["clock"]["rate"]
        newest = next((piece for piece in reversed(pieces) if piece[1] == state["track"]), None)
        if newest is None or not stream:
            return newest, 0.0
        for place in range(len(pieces) - 1, -1, -1):
            sound, of, begin, rate = pieces[place]
            here = sound + ((frame - begin) * stream // rate if rate else 0)
            if of == track and frame >= begin and (place + 1 == len(pieces) or here <= pieces[place + 1][0]):
                return newest, (newest[0] - here) / stream
        return newest, 0.0

    def place(self) -> tuple[float, int]:
        """Where the song is now and the rate of its frames, to be kept."""
        form = self._format()
        if form is None:
            return self._at_open or (0.0, 0)
        place = self._place_of(form)
        at = place["at"] + max(0, time.perf_counter_ns() - place["moment"]) * 1e-9 * place["speed"]
        return (min(at, self._state["frames"] / form["rate"]) if self._state["frames"] >= 0 else at), form["rate"]

    def close(self) -> None:
        """Every thread of the engine ends here. A file that gives no answer is not waited for."""
        for jobs in self._asked.values():
            for job in jobs:
                job.stop()
        self._asker.close()
        self._engine.close()
