"""The music's process from its start to its end (``Docs/Future_Work/ShittyMusicPlayer/Music_Process.md``, 2 to 7).

One thread decides, in its event loop: the queue, the engine's commands, the windows, the state. It sleeps on the engine's
event, the pipe and the system's messages. It has one timer, a single shot, for what is to be written: two seconds after
something has changed, and once a minute while a song plays. At rest none runs.

It lives as long as a window of the Dashboard or the player is there. Until its last word is said, a window or a wish that
comes takes the end back.
"""
from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from secrets import token_hex
from typing import Any

from PySide6.QtCore import QCoreApplication, QObject, Qt, QTimer, Signal

from core.audio.news import notifier
from core.logging.logger import get_logger
from core.music_link import words
from core.music_link.where import MusicLock, pipe_name
from core.running_apps import RunningApps
from smp.host import files
from smp.host.helper import Helper
from smp.host.kept import QUEUE, Kept
from smp.host.playback import PlaybackService
from smp.host.queue import FOLDER, HAND
from smp.host.server import Pipe, Window
from smp.host.sound import MemoryTime
from smp.host.system import System

logger = get_logger(__name__)

#: A start that nobody comes to ends.
ALONE_AT_START_S = 10
#: Windows that are gone without a word may come back: so long at most the music plays on for them.
ALONE_S = 600
SAVE_SOON_S, SAVE_PLACE_S = 2, 60
#: What could not be written is tried again after this, and then after twice as long each time, up to an hour.
OWES_S, OWES_MOST_S = 10, 3600
#: One window waits for another one that is to come forward.
ASK_S = 10.0
#: The fade before the end, and the windows that are to hear of it, are not waited for any longer.
FADE_MOST_S, LAST_WORD_S = 2.0, 0.5
#: Songs that were added or opened are answered "done" before they are found: the end waits so long for them, but for the system's.
READ_MOST_S = 10.0


@dataclass(eq=False)
class _Reading:
    """Files and folders that are being looked through."""

    window: Window
    paths: list[str]
    replaces: bool
    play: bool
    over: bool = False


class Music(QObject):
    _later = Signal(object, object)

    def __init__(self, engine: Any, core: Any, *, silent: bool, kept: Kept, lock: MusicLock, product: str) -> None:
        super().__init__()
        self._later.connect(lambda call, values: call(*values), Qt.ConnectionType.QueuedConnection)
        self.run_name = token_hex(8)
        self._lock, self._kept = lock, kept
        self._engine = engine
        self._time = MemoryTime(engine) if silent else None
        self._number, self._told, self._is_dirty = 0, {}, False
        self._reader = Helper("music reads")
        self._readings: list[_Reading] = []
        self._asks: dict[int, tuple[Window, int, Window, float]] = {}  # by our number: who wishes, its number, who is asked, until when
        self._ask_number = self._shown_number = 0
        self._leaves = ""                                              # why it goes at the next pause or song
        self._ending, self._last_word = "", False
        self._ends_since = 0.0
        self._awake = False
        self.service = PlaybackService(engine, core, silent=silent, changed=self._dirty, news=self._news, moved=self._on_moved,
                                       later=lambda call, *values: self._later.emit(call, values),
                                       doubts=self._note_doubts)
        self._pipe = Pipe(hello=words.hello(product, run=self.run_name), state=lambda: self._told, came=self._on_came,
                          gone=self._on_gone, wished=self._on_wish, answered=self._on_answer)
        self._link = RunningApps(words.ROLE, parent=self)
        self._save = self._timer(self._on_save)
        self._owes_s = OWES_S
        self._asked = self._timer(self._on_asked_for_too_long)
        self._alone = self._timer(self._on_alone)
        self._patience = self._timer(self._on_patience)
        self._notifier = notifier(engine.event(), self.service.hear, self)
        self._system: Any = None
        self._restore()

    def _timer(self, call: Callable[[], None]) -> QTimer:
        timer = QTimer(self, singleShot=True)
        timer.timeout.connect(call)
        return timer

    def _restore(self) -> None:
        queue, place = self._kept.read()
        place = place or {}
        try:
            if "volume" in place:
                self.service.set_volume(_share(place["volume"]))
                self.service.mute(bool(place["muted"]))
                self.service.player = str(place["player"])
            entry, at, rate = place.get("entry"), _seconds(place.get("place", 0.0)), int(place.get("rate", 0))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            logger.warning("[MUSIC] the kept place is of no use: %s", exc)
            place, entry, at, rate = {}, None, 0.0, 0
        if queue is not None:
            try:
                fits = place.get("queue") == queue["name"]
                self.service.queue.restore(queue, entry if fits else None)
            except (ValueError, TypeError, KeyError) as exc:
                self._kept.put_aside(QUEUE, exc)
            else:
                if not fits:
                    logger.info("[MUSIC] the kept place belongs to another queue: this one begins at its beginning")
                current = self.service.queue.current
                here = fits and current is not None and current.number == entry
                killed = [name for what in ("opening", "shunned") if isinstance(self._lock.left.get(what), list)
                          for name in self._lock.left[what] if isinstance(name, str)]
                self.service.begin(at if here else 0.0, rate if here else 0, killed)
        self._unkept = self._kept.fault
        self._saved_mark = self.service.queue.mark
        self._saved_rest = self._rest()

    def _note_doubts(self, opening: list[str], shunned: list[str]) -> None:
        """Not behind the last word: whoever ends as it should blames no song."""
        if not self._last_word:
            self._lock.note(opening=opening, shunned=shunned)

    def start(self) -> str | None:
        """Why it cannot be reached; None: it is there now."""
        if problem := self._pipe.listen(pipe_name()):
            return problem
        self._system = System(self._on_session_end, self._on_sleep)
        self._link.start()
        self._alone.start(ALONE_AT_START_S * 1000)
        self._tell()
        return None

    # what the windows get ---------------------------------------------------------------------------------------------------
    def _dirty(self) -> None:
        """Something may be another one. However much of it at once, the windows are told once."""
        if not self._is_dirty:
            self._is_dirty = True
            self._later.emit(self._tell, ())

    def _tell(self) -> None:
        self._is_dirty = False
        service = self.service
        shown = max((window for window in self._pipe.known() if window.shows_player), key=lambda window: window.shows_player,
                    default=None)
        state = {"say": "state", **service.state(), "unkept": self._unkept,
                 "windows": [{"product": window.product, "process": window.process, "shows": list(window.shows)}
                             for window in self._pipe.known()],
                 "shown": shown and {"product": shown.product, "process": shown.process}}
        state["queue"]["reading"] = bool(self._readings)
        if any(reading.play and reading.replaces for reading in self._readings):       # Play was pressed, and the songs are looked for
            state["playing"] = True
            state["phase"] = state["phase"] if state["phase"] == "playing" else "opening"
        if self._time is not None:
            self._time.run(service.wanted or service.output_open)
        self._keep_awake(state["phase"] == "playing")
        if state != {name: value for name, value in self._told.items() if name != "number"}:
            self._number += 1
            self._told = {**state, "number": self._number}
            self._pipe.tell_state()
        self._plan_save()
        if self._ending and not self._last_word and service.rests and not self._waits_for_songs():
            self._last_words()

    def _news(self, what: str, **more: Any) -> None:
        self._pipe.tell_news(what, **more)

    def _keep_awake(self, on: bool) -> None:
        if on != self._awake and self._system is not None:
            self._awake = on
            self._system.keep_awake(on)

    # the windows ------------------------------------------------------------------------------------------------------------
    def _on_came(self, window: Window) -> None:
        if window.is_app:
            self._alone.stop()
            if self._leaves == "left_alone":
                self._leaves = ""
                self.service.end_with_this(False)
            self._take_back()
        self._dirty()

    def _on_gone(self, window: Window) -> None:
        if self._last_word:
            return self._go_when_heard()
        self._asks = {n: ask for n, ask in self._asks.items() if ask[0] is not window}
        for n in [n for n, ask in self._asks.items() if ask[2] is window]:
            self._refuse_ask(n, "The other window was closed meanwhile.")
        self._dirty()
        if not window.is_app or any(one.is_app for one in self._pipe.known()):
            return
        if window.closes:
            self._end("last_window")
        elif not self._ending:
            self._alone.start(ALONE_S * 1000)                # also where it makes room with this song: that one may never end
            if not self._leaves:
                self._leave("left_alone")

    def _on_alone(self) -> None:
        self._end(self._leaves or "nobody_came")

    def _on_wish(self, window: Window, wish: dict[str, Any]) -> None:
        """Whatever becomes of it, it has an answer: a face that hears nothing takes the player for hung."""
        try:
            self._do(window, wish)
        except Exception:
            logger.exception("[MUSIC] the wish '%s' of %s failed", wish["do"], window)
            self._pipe.answer(window, wish["n"], "The player could not do this. Its log says why.")
            self._dirty()

    def _do(self, window: Window, wish: dict[str, Any]) -> None:
        do, n, service, refused = wish["do"], wish["n"], self.service, None
        if window.is_app and do not in ("close", "make_room"):
            self._take_back()
        if do == "play":
            opening = next((reading for reading in reversed(self._readings) if reading.replaces), None)
            if opening:
                opening.play = True
            else:
                refused = service.play()
        elif do == "pause":
            self._pause()
        elif do in ("next", "previous"):
            refused = service.step(do, wish["seen"], window)
        elif do == "seek":
            refused = service.seek(wish["place"], wish["seen"])
        elif do == "volume":
            service.set_volume(wish["volume"])
        elif do == "mute":
            service.mute(wish["on"])
        elif do == "choose":
            if wish["player"] != words.OURS:
                self._nothing_plays_when_found()
            service.choose_player(wish["player"])
            self._rest_if_leaving()
        elif do == "song":
            self._forget_readings(only_new_queues=True)
            refused = service.choose_song(wish["song"], window)
        elif do == "repeat":
            service.set_repeat(wish["repeat"])
        elif do == "shuffle":
            service.shuffle(wish["on"])
        elif do == "remove":
            refused = service.remove(wish["songs"], window)
        elif do == "move":
            refused = service.move(wish["songs"], wish["before"])
        elif do in ("open", "add"):
            self._read(window, wish["paths"], replaces=do == "open", play=wish.get("play", False))
        elif do == "queue":
            songs = service.queue.page(wish["first"], min(wish["most"], words.PAGE_MOST))
            return self._pipe.answer(window, n, queue=service.queue.name, first=wish["first"],
                                     songs=[{"id": service.queue.id_of(entry), "path": entry.song.path} for entry in songs])
        elif do == "come_forward":
            return self._pass_on(window, n, wish["show"])
        elif do == "player_window":
            refused = self._note_shown(window, wish["on"])
        elif do == "make_room":
            if not window.is_app:
                refused = "Only the Dashboard and the player may start the music anew."
        elif do == "close":
            window.closes = True
        self._pipe.answer(window, n, refused)
        if do == "make_room" and refused is None:
            self._end("room") if wish["now"] else self._leave("room")
        self._dirty()

    def _pause(self) -> None:
        self._nothing_plays_when_found()
        self.service.pause()
        self._rest_if_leaving()

    def _nothing_plays_when_found(self) -> None:
        """Songs that are still looked for do not begin to play by themselves."""
        for reading in self._readings:
            reading.play = False

    def _pass_on(self, window: Window, n: int, show: str) -> None:
        """One window wishes that another brings this to the screen. The one that came last is asked first."""
        what = {words.PLAYER_WINDOW: "the player's window", words.DISPLAYS: "the displays"}[show]
        if not window.is_app:
            return self._pipe.answer(window, n, "The Screensaver cannot bring another window to the front.")
        other = next((one for one in reversed(self._pipe.known()) if one is not window and show in one.shows), None)
        if other is None:
            return self._pipe.answer(window, n, f"No other app that can show {what} is open.")
        self._ask_number += 1
        self._asks[self._ask_number] = window, n, other, time.monotonic() + ASK_S
        if not self._asked.isActive():
            self._asked.start(round(ASK_S * 1000) + 1)
        self._pipe.say(other, {"say": "ask", "n": self._ask_number, "do": "come_forward", "show": show})

    def _refuse_ask(self, ask: int, reason: str) -> None:
        asker, number, *_ = self._asks.pop(ask)
        self._pipe.answer(asker, number, reason)

    def _on_asked_for_too_long(self) -> None:
        """The other window hangs, or takes its time. Whoever wished it is told, and not that the player hangs."""
        now = time.monotonic()
        for ask in [ask for ask, (*_, until) in self._asks.items() if until <= now]:
            self._refuse_ask(ask, "The other app does not answer.")
        if self._asks:
            self._asked.start(round((min(until for *_, until in self._asks.values()) - now) * 1000) + 1)

    def _on_answer(self, window: Window, answer: dict[str, Any]) -> None:
        ask = self._asks.get(answer["n"])
        if ask is None or ask[2] is not window:
            return
        del self._asks[answer["n"]]
        refused = None if answer.get("done") is True else str(answer.get("reason") or "The other window did not do it.")
        self._pipe.answer(ask[0], ask[1], refused, process=window.process)

    def _note_shown(self, window: Window, on: bool) -> str | None:
        if not window.is_app:
            return "The Screensaver has no window of the player."
        if on:
            self._shown_number += 1
        window.shows_player = self._shown_number if on else 0
        return None

    # files and folders ------------------------------------------------------------------------------------------------------
    def _read(self, window: Window, paths: list[str], *, replaces: bool, play: bool) -> None:
        if replaces:
            self._forget_readings()
        reading = _Reading(window, paths, replaces, play)
        self._readings.append(reading)

        def look() -> None:
            try:
                found = files.find(paths, lambda: reading.over)
                source = (FOLDER, paths[0]) if len(paths) == 1 and os.path.isdir(paths[0]) else (HAND, "")
                self._later.emit(self._on_found, (reading, found, source))
            except Exception:
                logger.exception("[MUSIC] looking for songs failed")
                self._later.emit(self._on_found, (reading, None, (HAND, "")))

        self._reader.submit(reading, look)
        self._dirty()

    def _forget_readings(self, *, only_new_queues: bool = False) -> None:
        """Nobody wants these any more. A folder that gives no answer keeps its thread, and the next one gets another."""
        for reading in [one for one in self._readings if one.replaces or not only_new_queues]:
            reading.over = True
            self._readings.remove(reading)
            self._reader.leave(reading)

    def _on_found(self, reading: _Reading, found: files.Found | None, source: tuple[str, str]) -> None:
        """``None``: the looking itself has failed."""
        if reading.over:
            return
        self._readings.remove(reading)
        unseen, found = found is None, found or files.Found()
        logger.info("[MUSIC] %d songs found, %d left out", len(found.songs), found.left)
        if found.songs and reading.replaces:
            self.service.open(found.songs, source, play=reading.play, hand=reading.window)
        elif found.songs:
            self.service.add(found.songs, reading.window)
        if found.left or not found.songs:
            reason = "The player could not look through this. Its log says why." if unseen else \
                "There is no music here that the player can play." if not found.songs else \
                f"{found.left} could not be added: the player cannot play them, or they are not there." if found.left > 1 else \
                "One could not be added: the player cannot play it, or it is not there."
            self._news("left_out", count=found.left, names=found.names, reason=reason)
        self._rest_if_leaving()
        self._dirty()

    # what is kept -----------------------------------------------------------------------------------------------------------
    def _rest(self) -> tuple:
        """What is kept beside the queue and is to be written soon when it changes."""
        service, current = self.service, self.service.queue.current
        stands = None if service.wanted else round(service.place()[0], 1)
        return current and current.number, stands, service.volume, service.muted, service.player

    def _plan_save(self) -> None:
        if self._ending:
            return
        if (self.service.queue.mark, self._rest()) != (self._saved_mark, self._saved_rest):
            if not self._save.isActive() or self._save.remainingTime() > SAVE_SOON_S * 1000:
                self._save.start(SAVE_SOON_S * 1000)
        elif self._kept.owes and not self._save.isActive():
            self._save.start(self._owes_s * 1000)
            self._owes_s = min(2 * self._owes_s, OWES_MOST_S)
        elif self.service.wanted and not self._save.isActive():
            self._save.start(SAVE_PLACE_S * 1000)

    def _on_save(self) -> None:
        self._kept.write(*self._records())
        self._plan_save()

    def _records(self) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        service = self.service
        at, rate = service.place()
        queue, current, mark = service.queue, service.queue.current, service.queue.mark
        record = None if mark == self._saved_mark else queue.record()
        self._saved_mark, self._saved_rest = mark, self._rest()
        return record, {"queue": queue.name, "entry": current and current.number, "place": round(at, 3), "rate": rate,
                        "volume": service.volume, "muted": service.muted, "player": service.player}

    def on_unkept(self, sentence: str) -> None:
        """From the writing thread: nothing can be written, or it can again."""
        def told() -> None:
            self._unkept, self._owes_s = sentence, OWES_S
            self._dirty()

        self._later.emit(told, ())

    # the system -------------------------------------------------------------------------------------------------------------
    def _on_sleep(self) -> None:
        logger.info("[MUSIC] the PC goes to sleep: paused")
        self._pause()
        self._on_save()

    def _on_session_end(self) -> None:
        """Nothing is waited for but the disk: the system may end this process as soon as this returns."""
        if self._last_word:
            return
        self._ending = "session"
        logger.info("[MUSIC] it ends: %s", words.ENDS["session"])
        self._last_words()

    # its end ----------------------------------------------------------------------------------------------------------------
    def _leave(self, why: str) -> None:
        """At the next pause or change of song, and at once when nothing plays and no songs are being looked for."""
        self._leaves = why
        logger.info("[MUSIC] it ends with this song: %s", words.ENDS[why])
        self.service.end_with_this(True)
        self._rest_if_leaving()

    def _rest_if_leaving(self) -> None:
        if self._leaves and not self.service.wanted and not self._readings:
            self._end(self._leaves)

    def _on_moved(self) -> None:
        if self._leaves:
            self._end(self._leaves)

    def _end(self, why: str) -> None:
        if self._ending:
            return
        self._ending, self._ends_since = why, time.monotonic()
        logger.info("[MUSIC] it ends: %s", words.ENDS[why])
        self.service.hush()
        self._patience.start(round(FADE_MOST_S * 1000))
        self._dirty()

    def _waits_for_songs(self) -> bool:
        """It is silent and could go, but songs that somebody was told "done" for are not in the queue yet."""
        return bool(self._readings) and time.monotonic() - self._ends_since < READ_MOST_S

    def _take_back(self) -> None:
        """Somebody is there again before the last word was said: nothing has to start anew."""
        if self._ending in ("", "room") or self._last_word:
            return
        logger.info("[MUSIC] the end is taken back")
        self._ending = self._leaves = ""
        self._patience.stop()
        self.service.end_with_this(False)
        self.service.unhush()

    def _last_words(self) -> None:
        """It is silent. What is kept is written, and everybody hears that this is the end and no crash."""
        self._last_word = True
        self._lock.note(opening=[], shunned=[])              # the system may end it behind this, and no song is to blame
        played = self._ending == "room" and self.service.wanted
        self._pipe.stop_listening()
        for timer in (self._save, self._alone):
            timer.stop()
        self._forget_readings()
        if not self._kept.close(*self._records()):
            logger.warning("[MUSIC] what was last changed is not kept")
        for window in self._pipe.known():
            self._pipe.say(window, {"say": "end", "why": self._ending, "played": played})
            window.socket.flush()
        self._patience.start(round(LAST_WORD_S * 1000))
        self._go_when_heard()

    def _go_when_heard(self) -> None:
        if not self._pipe.windows:
            self._patience.start(0)

    def _on_patience(self) -> None:
        if self._last_word:
            QCoreApplication.exit(0)
        elif self._ending:
            if self._waits_for_songs():
                return self._patience.start(round((self._ends_since + READ_MOST_S - time.monotonic()) * 1000) + 1)
            logger.warning("[MUSIC] no silence within %.0f s, or songs that are not found in time", FADE_MOST_S)
            self._last_words()

    def close(self) -> None:
        """Behind the event loop: the engine first, then the last write, however long the disk takes, for what the next process
        writes must not be overwritten by it. Then the lock, and only then is it gone for our apps, so that whoever waits for
        that finds the way free."""
        self._notifier.setEnabled(False)
        self._notifier.deleteLater()
        if self._time is not None:
            self._time.close()
        self._reader.close()
        self.service.close()
        if self._system is not None:
            self._system.close()
        self._kept.wait()
        self._lock.release()
        self._link.close()


def _share(value: object) -> float:
    return min(max(float(value), 0.0), 1.0)


def _seconds(value: object) -> float:
    return max(float(value), 0.0) if float(value) < 1e7 else 0.0


def run(argv: list[str]) -> int:
    """The process. Its exit code says what became of it (``words.EXITS``)."""
    started = time.perf_counter()
    product = next((one.partition("=")[2] for one in argv if one.startswith(words.STARTER_FLAG + "=")), "")
    hello = words.hello(product)
    lock = MusicLock()
    if not lock.take({name: hello[name] for name in ("process", "session", "product", "version")}):
        return words.TAKEN                                       # before anything is written: the log is the other one's
    from core.diagnostics.experiment_flags import activate_experiment_flags, parse_experiment_flags
    from core.logging.logger import (
        flush_and_close_logging, get_log_dir, resolve_logging_bootstrap_profile, set_forced_log_dir, setup_logging,
    )

    flags = parse_experiment_flags(argv)
    activate_experiment_flags(flags)
    set_forced_log_dir(os.path.join(flags.log_dir or get_log_dir(), "music"))
    asked = resolve_logging_bootstrap_profile(argv)
    setup_logging(debug=asked.debug, verbose=asked.verbose, lifecycle=asked.lifecycle)
    sys.excepthook = lambda *what: logger.error("[MUSIC] an error nobody caught", exc_info=what)
    try:
        return _run(argv, product, lock, flags.app_sounds, started)
    except Exception:
        logger.exception("[MUSIC] it could not run")
        return 1
    finally:
        flush_and_close_logging()


def _run(argv: list[str], product: str, lock: MusicLock, wish: bool | None, started: float) -> int:
    from core.audio.admission import hushed
    from core.audio.core_module import AudioCoreUnavailable
    from core.settings.storage_paths import get_library_dir
    from core.windows.desktop_context import desktop_name
    from smp.host.sound import make_engine
    from smp.host.system import outlives_its_starter

    app = QCoreApplication(argv[:1])
    why_silent = hushed(desktop=desktop_name(), wish=wish)
    try:
        engine, core = make_engine(why_silent is not None)
    except AudioCoreUnavailable as exc:
        logger.error("[MUSIC] no audio core: %s", exc.reason)
        lock.release()
        return words.NO_CORE
    lives, how = outlives_its_starter()
    (logger.info if lives else logger.warning)(
        "[MUSIC] started by %s; %s its starter: %s; %s", product or "nobody we know", "it outlives" if lives else "it ends with", how,
        f"silent, {why_silent}" if why_silent else "its sound goes to a device once somebody presses Play")
    if lock.fault is not None:
        logger.warning("[MUSIC] the library's folder cannot be used: %s", lock.fault)
    music: Music | None = None
    kept = Kept(get_library_dir(), lambda sentence: music and music.on_unkept(sentence), works=lock.fault is None)
    music = Music(engine, core, silent=why_silent is not None, kept=kept, lock=lock, product=product)
    try:
        if problem := music.start():
            logger.error("[MUSIC] nobody can reach it: %s", problem)
            return words.NO_PIPE
        logger.info("[MUSIC] it is there after %.0f ms", (time.perf_counter() - started) * 1000)
        return app.exec()
    finally:
        music.close()
        logger.info("[MUSIC] it is gone")
